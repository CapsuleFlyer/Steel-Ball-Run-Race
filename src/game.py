"""Smart Racing Championship: Tkinter desktop game and algorithm visualizer.

Artwork for menus and in-race text comes from ui_theme.py, through ui_screens.py.

Run:  python run.py   (from the repository root)
"""
from __future__ import annotations
import tkinter as tk
from tkinter import ttk
import os, tempfile, time
from PIL import Image, ImageTk
from src.core.algorithms import *
from src.core.tracks import CIRCUITS, THEMES, MAX_SEED, make_track, random_seed
from src.engine import advisor, controls, planner
from src.engine.race import Race, TIME_LIMIT
from src.audio import Audio
from src.ui import cutin, layout, menu_stage, render_background, sprites
from src.ui import ui_screens as screens
from src.ui import scenes, sidebar as sb, algo_scenes, lab_scene
from src import championship as champ_mod
from src.championship import Championship
from src.engine import stats

PERF=bool(os.environ.get('SBR_PERF'))        # SBR_PERF=1 python run.py  prints menu timings to the console

# colours come from the palette in ui_theme.py
BG=screens.hexc('navy'); PANEL=screens.hexc('ink'); GOLD=screens.hexc('gold'); TEXT=screens.hexc('cream')
RIDER_COLOURS=['gold','teal','green','pink']          # Johnny, Gyro, Diego, Hot Pants
COLOURS=[screens.hexc(c) for c in RIDER_COLOURS]
MENU=[  # bar label, colour, description title, description, App method
    ('START CHAMPIONSHIP','pink','CHAMPIONSHIP','Three random circuits with points after each.','start_champ'),
    ('QUICK RACE','teal','QUICK RACE','Pick a circuit, a route objective and a seed.','quick_race'),
    ('ROUTE PLANNER','blue','TRACK EXPLORER','Compare BFS, DFS, Dijkstra and A* routes.','explorer'),
    ('ALGORITHM LAB','purple','ALGORITHM LAB','Run the algorithms and read their results.','lab'),
    ('DASHBOARD','orange','DASHBOARD','Standings, race history and the top three.','dashboard'),
    ('HOW TO PLAY','olive','HOW TO PLAY','Controls and race rules.','how_to_play')]
PRESETS=['Balanced','Speed','Economy','Safety']
COUNTDOWN=3.0
SETTLE=0.08   # seconds a key combination must be held, so two-key diagonals register
CUTIN_TIME=2.2   # how long the nitro cut-in stays up, in race seconds
CUTIN_SLIDE=0.18 # slide-in and slide-out time
RIDER_SCALE=layout.RIDER_SCALE   # rider size; the map is bigger now, so the horses can be too

class App(tk.Tk):
    def __init__(self):
        super().__init__();self.title('Smart Racing Championship | DAA');self.configure(bg=BG)
        # fullscreen by default (F11 in the menus switches to a window); the map is as big as the screen height allows
        self.fullscreen=True;self.attributes('-fullscreen',True);self.apply_layout()
        self.champ=Championship();self.hall=champ_mod.load_hall();self.scene=None;self.map_cache={};self.algo_cache={};self.algo_states={};self.preset=tk.StringVar(value='Balanced');self.circuit=tk.IntVar(value=0);self.seed=random_seed()
        self.track=make_track(0,self.seed);self.race=None;self.state='menu';self.championship_mode=False;self.championship_index=0
        self.held=set();self.release_jobs={};self.loop_job=None;self.sprite_cache={};self.background_cache={}
        self.photo=screens.Photos();self.hud_photo=screens.Latest();self.menu_index=0;self.setup=None
        self.menu_stage=None;self.stage_items=None;self.stage_photos=None;self.intro_pending=True;self.perf=[0,0.0,0.0,0,0,time.monotonic()]     # the riders' menu stage (src/ui/menu_stage.py)
        self.bind_all('<KeyPress>',self.key_down);self.bind_all('<KeyRelease>',self.key_up)
        self.bind('<FocusOut>',self.focus_lost)
        self.audio=Audio();self.protocol('WM_DELETE_WINDOW',self.quit_game)
        self.build_menu()
    def apply_layout(self):
        """Work out the screen size, the map size (same 7:6 shape at any size) and the panel width."""
        sw,sh=self.winfo_screenwidth(),self.winfo_screenheight()
        if not self.fullscreen:                       # window: leave room for the title bar and taskbar
            sw,sh=int(sw*0.94),sh-110
            self.geometry(f'{sw}x{sh}+{(self.winfo_screenwidth()-sw)//2}+0')
        self.screen_w,self.screen_h=sw,sh
        fit=layout.map_layout(sw,sh)
        self.zoom,self.mw,self.mh,self.side_w=fit['zoom'],fit['mw'],fit['mh'],fit['side']
        self.sprite_cache={};self.background_cache={}
    def toggle_fullscreen(self):
        if self.race is not None:return               # not mid-race: the map and roads were built for this size
        self.fullscreen=not self.fullscreen;self.attributes('-fullscreen',self.fullscreen)
        self.update_idletasks();self.apply_layout();self.build_menu()
    def quit_game(self):
        self.audio.shutdown();self.destroy()
    def clear(self):
        if self.loop_job:self.after_cancel(self.loop_job);self.loop_job=None
        self.held.clear();self.audio.gallop(False);self.audio.stop_voice()
        for w in self.winfo_children():w.destroy()
    def btn(self,parent,label,cmd):return tk.Button(parent,text=label,command=cmd,bg=screens.hexc('indigo'),fg=TEXT,activebackground=screens.hexc('pink'),activeforeground='white',relief='flat',font=('Arial',11,'bold'),padx=14,pady=7,cursor='hand2',takefocus=0)
    def popup_header(self,win,text,colour='gold'):
        tk.Label(win,image=self.photo(screens.banner(text,None,colour),screens.snap(0.67)),bg=BG).pack(pady=(6,0))
    # ---------------------------------------------------------------- poster menus
    def poster(self):
        """Full-window canvas with the poster background.  Returns the layout scale."""
        self.clear();W,H=self.screen_w,self.screen_h
        self.stage=tk.Canvas(self,width=W,height=H,bg=BG,highlightthickness=0);self.stage.pack(fill='both',expand=True)
        self.bg_item=self.stage.create_image(0,0,image=self.photo(screens.background(W,H)),anchor='nw');self.stage_items=None
        self.stage.bind('<Motion>',self.mouse_move);self.stage.bind('<Button-1>',self.mouse_click)
        self.stage.focus_set();self.hits=[]
        return screens.snap(min(W/1380,H/990),2)
    def stamp(self,img,x,y,scale,anchor='center',tag='menu'):
        self.stage.create_image(x,y,image=self.photo(img,scale),anchor=anchor,tags=tag)
    def build_menu(self):
        self.state='menu';self.audio.play_music('menu');self.race=None;self.setup=None;self.ui_scale=self.poster();self.hero_frame=-1
        W,H,s=self.screen_w,self.screen_h,self.ui_scale
        self.stamp(screens.title('STEEL BALL RUN',27,3),W*0.27,H*0.17,s,tag='static')
        self.stamp(screens.label('SMART RACING CHAMPIONSHIP','gold_l'),W*0.28,H*0.26,s,tag='static')
        self.draw_menu();self.animate_menu()
    def draw_footer(self,hints,head,text):
        W,H,s=self.screen_w,self.screen_h,self.ui_scale
        footer=screens.footer(W,s,tuple(hints))
        self.stamp(screens.strip(W,s,head,text),0,H-footer.height*s,s,'sw')
        self.stamp(footer,0,H,s,'sw')
    def draw_bars(self,rows,top,step):
        """rows = (label, colour, small caption); remembers where each bar is for the mouse."""
        W,H,s=self.screen_w,self.screen_h,self.ui_scale;self.hits=[]
        for i,(text,colour,sub) in enumerate(rows):
            x,y=W*0.72,H*(top+step*i)
            self.stamp(screens.bar(text,colour,i==self.menu_index,sub),x,y,s)
            self.hits.append((x-290*s,y-H*step/2,x+290*s,y+H*step/2))
    def draw_menu(self):
        self.stage.delete('menu')
        self.draw_bars([(m[0],m[1],None) for m in MENU],0.17,0.112)
        _,_,head,text,_=MENU[self.menu_index]
        self.draw_footer([('W/S','SELECT'),('ENTER','CONFIRM')],head,text)
    def animate_menu(self):
        if self.state not in ('menu','setup','help'):return
        if self.state!='help':self.draw_stage()
        self.loop_job=self.after(16,self.animate_menu)              # a steady fast poll keeps frame timing even; it costs nothing when the picture has not changed
    def stage_focus(self):
        """Which rider the highlighted menu entry points at (None = all four)."""
        if self.state=='setup':return menu_stage.SETUP_FOCUS.get(self.setup['rows'][self.menu_index])
        return menu_stage.MENU_FOCUS[self.menu_index]
    def draw_stage(self):
        W,H,s=self.screen_w,self.screen_h,self.ui_scale;now=time.monotonic();t0=time.perf_counter()
        if self.menu_stage is None or self.menu_stage.key!=(W,H,s):
            self.menu_stage=menu_stage.MenuStage(W,H,s,intro=self.intro_pending,background=screens.background(W,H));self.intro_pending=False      # the intro plays once per run
        st=self.menu_stage;st.update((self.state,self.menu_index),self.stage_focus(),now)
        img=st.render(now)
        if img is None:
            if self.stage_items is not None:return                  # nothing changed since the last frame: no work for Tk
            img=st.render(now,force=True)
        if self.stage_items is None:                                # fresh canvas: the first frame sends every tile
            self.stage_items=[None]*len(st.tiles);self.stage_photos=[None]*len(st.tiles);st.reset_diff()
        t1=time.perf_counter();sent=st.changed(img)                 # Tk only gets the tiles that changed
        for i,(x0,y0,x1,y1),piece in sent:
            if self.stage_photos[i] is None:
                self.stage_photos[i]=ImageTk.PhotoImage(piece)
                self.stage_items[i]=self.stage.create_image(st.x0+x0,st.y0+y0,image=self.stage_photos[i],anchor='nw',tags='hero')
                self.stage.tag_raise(self.stage_items[i],self.bg_item)     # just above the poster, below the title, bars and footer
            else:self.stage_photos[i].paste(piece)
        t2=time.perf_counter()
        if PERF:self.perf_note(t1-t0,t2-t1,len(sent),len(st.tiles))
    def perf_note(self,picture,tk,sent,total):
        """SBR_PERF=1 prints, once a second, how long the menu stage takes: making the picture, and handing it to Tk."""
        p=self.perf;p[0]+=1;p[1]+=picture;p[2]+=tk;p[3]+=sent;p[4]=total
        if time.monotonic()-p[5]>=1.0:
            n=p[0];print(f'menu stage: {n} updates/s | picture {p[1]/n*1000:.1f} ms | Tk {p[2]/n*1000:.1f} ms | {p[3]/n:.0f}/{p[4]} tiles sent per update',flush=True)
            self.perf=[0,0.0,0.0,0,total,time.monotonic()]
    def how_to_play(self):
        self.state='help';s=self.ui_scale=self.poster();self.hero_frame=-1;W,H=self.screen_w,self.screen_h
        self.stamp(screens.title('HOW TO PLAY',28,2),W*0.5,H*0.11,s,tag='static')
        self.stamp(screens.controls_board(),W*0.5,H*0.37,s,tag='static')
        rules=(('HOLD A DIRECTION AT A JUNCTION TO PICK THE ROAD','','cream'),('HOLD TWO KEYS FOR DIAGONALS','','cream'),
               ('HOLD THE OPPOSITE DIRECTION TO TURN BACK','','cream'),('VISIT CHECKPOINTS 1-12, THEN THE START GATE','','gold'),
               ('ONE NITRO AT A TIME. 20S COOLDOWN','','gold'),
               ('2 LAPS. EVERY TRACK IS RANDOM','','gold'))
        self.stamp(screens.info_board(rules,300),W*0.5,H*0.68,s,tag='static')
        self.draw_footer([('ESC','BACK')],'WHITE DOTS','mark the road you will take next.')
        self.animate_menu()
    def start_champ(self):self.setup_race(championship=True)
    def quick_race(self):self.setup_race(championship=False)
    def setup_race(self,championship=False):
        self.state='setup';self.race=None;self.ui_scale=self.poster();self.hero_frame=-1;self.menu_index=0
        self.setup={'championship':championship,'circuit':0 if championship else self.circuit.get(),'preset':PRESETS.index(self.preset.get()),'seed':'',
                    'rows':([] if championship else ['circuit'])+['preset','seed','start','back']}
        W,H,s=self.screen_w,self.screen_h,self.ui_scale
        self.stamp(screens.title('CHAMPIONSHIP' if championship else 'QUICK RACE',27,3),W*0.27,H*0.13,s,tag='static')
        self.stamp(screens.label('THREE CIRCUITS, ONE SEED' if championship else 'SET UP YOUR RACE','gold_l'),W*0.28,H*0.235,s,tag='static')
        self.stamp(screens.label(f'LAST SEED: {self.seed}'),W*0.28,H*0.29,s,tag='static')
        self.draw_setup();self.animate_menu()
    def draw_setup(self):
        st=self.setup;self.stage.delete('menu')
        look={'circuit':(CIRCUITS[st['circuit']].upper(),'teal','CIRCUIT'),'preset':(PRESETS[st['preset']].upper(),'blue','ROUTE'),
              'seed':(st['seed'] or 'RANDOM','purple','SEED'),'start':('START RACE','pink',None),'back':('BACK','olive',None)}
        self.draw_bars([look[k] for k in st['rows']],0.24,0.125)
        help_text={'circuit':('CIRCUIT','Press A or D to change the circuit.'),'preset':('ROUTE OBJECTIVE','Press A or D. Used by the route planner.'),
                   'seed':('TRACK SEED','Type digits to replay a track. Blank is random.'),'start':('READY','Press Enter to build the track.'),
                   'back':('BACK','Return to the main menu.')}
        self.draw_footer([('W/S','SELECT'),('A/D','CHANGE'),('ENTER','CONFIRM'),('ESC','BACK')],*help_text[st['rows'][self.menu_index]])
    def change_setting(self,step):
        st=self.setup;row=st['rows'][self.menu_index]
        if row=='circuit':st['circuit']=(st['circuit']+step)%len(CIRCUITS)
        elif row=='preset':st['preset']=(st['preset']+step)%len(PRESETS)
        else:return
        self.audio.sfx('menu_move');self.draw_setup()
    def launch(self):
        st=self.setup;text=st['seed']
        self.seed=min(MAX_SEED,int(text)) if text and int(text)>0 else random_seed()
        self.preset.set(PRESETS[st['preset']]);self.championship_index=0;self.circuit.set(st['circuit'])
        self.stamp(screens.banner('BUILDING TRACK','PLEASE WAIT'),self.screen_w/2,self.screen_h/2,self.ui_scale,tag='static')
        self.update_idletasks()
        if st['championship']:self.start_championship()
        else:self.begin_race(False)
    def activate(self):
        self.audio.sfx('menu_confirm')
        if self.state=='menu':getattr(self,MENU[self.menu_index][4])()
        elif self.state=='setup':
            row=self.setup['rows'][self.menu_index]
            if row=='back':self.menu_index=0;self.build_menu()
            elif row=='start':self.launch()
            else:self.menu_index+=1;self.draw_setup()
    def menu_key(self,key):
        if self.state=='help':
            if key in ('escape','return','backspace'):self.audio.sfx('menu_move');self.build_menu()
            return
        setup=self.state=='setup'
        count=len(self.setup['rows']) if setup else len(MENU)
        redraw=self.draw_setup if setup else self.draw_menu
        if key in ('w','up','s','down'):self.menu_index=(self.menu_index+(-1 if key in ('w','up') else 1))%count;self.audio.sfx('menu_move');redraw()
        elif key in ('return','kp_enter','space'):self.activate()
        elif setup:
            digit=key[3:] if key.startswith('kp_') else key
            if key=='escape':self.audio.sfx('menu_move');self.menu_index=0;self.build_menu()
            elif key in ('a','left'):self.change_setting(-1)
            elif key in ('d','right'):self.change_setting(1)
            elif key=='backspace':self.setup['seed']=self.setup['seed'][:-1];self.draw_setup()
            elif len(digit)==1 and digit in '0123456789' and len(self.setup['seed'])<5:
                self.setup['seed']+=digit;self.menu_index=self.setup['rows'].index('seed');self.draw_setup()
    def bar_at(self,x,y):
        return next((i for i,(x0,y0,x1,y1) in enumerate(self.hits) if x0<=x<=x1 and y0<=y<=y1),None)
    def mouse_move(self,event):
        i=self.bar_at(event.x,event.y)
        if self.state in ('menu','setup') and i is not None and i!=self.menu_index:
            self.menu_index=i;self.audio.sfx('menu_move');(self.draw_setup if self.state=='setup' else self.draw_menu)()
    def mouse_click(self,event):
        if self.state=='help':self.audio.sfx('menu_move');self.build_menu();return
        i=self.bar_at(event.x,event.y)
        if i is None or self.state not in ('menu','setup'):return
        self.menu_index=i
        if self.state=='setup' and self.setup['rows'][i] in ('circuit','preset'):
            x0,_,x1,_=self.hits[i];self.change_setting(-1 if event.x<(x0+x1)/2 else 1)
        else:self.activate()
    # ---------------------------------------------------------------- race set-up
    def background(self,index):
        key=(index,self.seed)
        if key not in self.background_cache:
            path=os.path.join(tempfile.gettempdir(),f'src_map_{index}_{key[1]}.png')
            render_background.render(self.track,THEMES[index],out=path,bolts=False)
            with Image.open(path) as im:self.background_cache[key]=ImageTk.PhotoImage(im.resize((self.mw,self.mh),Image.NEAREST))
        return self.background_cache[key]
    def rider_frames(self,name):
        if name not in self.sprite_cache:
            size=(int(80*self.zoom*RIDER_SCALE),int(64*self.zoom*RIDER_SCALE))
            self.sprite_cache[name]={k:[ImageTk.PhotoImage(layout.scale_sprite(f,size)) for f in v] for k,v in sprites.load(name).items()}
        return self.sprite_cache[name]
    def begin_race(self,championship=False):
        index=self.circuit.get();self.championship_mode=championship
        self.track=make_track(index,self.seed)
        pace=champ_mod.DIFFICULTY[self.champ.difficulty] if championship else 1.0
        self.race=Race(self.track,self.preset.get(),opp_pace=pace)
        self.roads={k:[(x*self.zoom,y*self.zoom) for x,y in v] for k,v in render_background.road_points(self.track,THEMES[index]).items()}
        self.facing={r.id:'right' for r in self.race.racers};self.came_from=None
        self.audio.play_music(THEMES[index],restart=True);self.cd_shown=None
        self.state='ready';self.countdown=COUNTDOWN;self.manual=None;self.fresh=False;self.held_since=0.0
        self.events=[];self.popup=None;self.news=[];self.seen=0;self.watch_player();self.tracker=sb.RaceTracker(self.race)
        self.cutin=None;self.boost_seen={r.id:r.boosts for r in self.race.racers};self.nitro_denied=None
        self.route_on=False;self.route_preset=None;self.route_key=None;self.route_leg=None
        self.fuel_plan=None;self.fuel_key=None;self.refresh_fuel_plan();self.initial_stops=len(self.fuel_plan['stops'])
        self.race_screen()
    def race_screen(self):
        self.clear();index=self.circuit.get()
        top=tk.Frame(self,bg=BG);top.pack(fill='both',expand=True)
        self.canvas=tk.Canvas(top,width=self.mw,height=self.mh,bg=PANEL,highlightthickness=0);self.canvas.pack(side='left',anchor='n')
        side=tk.Canvas(top,width=self.side_w,height=self.screen_h,bg=PANEL,highlightthickness=0);side.pack(side='left',fill='both',expand=True)
        stage=self.championship_index+1 if self.championship_mode else None
        self.side=sb.Sidebar(side,self.side_w,self.screen_h,self.screen_w,self.track.name.upper(),stage,champ_mod.STAGES,self.seed,
                             f'QUICK RACE  {self.race.laps} LAPS',self.sidebar_button)
        side.bind('<Motion>',lambda e:self.side.move(e.x,e.y));side.bind('<Button-1>',lambda e:self.side.click(e.x,e.y))
        for r in self.race.racers:self.cutin_image(r)          # build the banners now, not mid-race
        self.bolt=screens.to_tk(render_background.bolt_icon(),render_background.SCALE*self.zoom)
        self.background_image=self.background(index);self.canvas.create_image(0,0,image=self.background_image,anchor='nw')
        self.images={r.id:self.rider_frames(r.sprite) for r in self.race.racers}
        self.refresh_sidebar()
        self.canvas.focus_set();self.last_tick=time.monotonic();self.hud_time=time.monotonic();self.loop()
    def sidebar_button(self,key):
        if key=='algorithm':self.side.toggle_drawer();self.refresh_sidebar()
        elif key=='route':self.explorer()
        elif key=='menu':self.build_menu()
    def refresh_sidebar(self):
        if self.state in ('ready','countdown','racing','paused'):
            self.side.refresh(self.race,self.tracker,self.race.clock,time.monotonic(),self.fuel_plan,self.events)
    # ---------------------------------------------------------------- keyboard
    def in_main_window(self,event):
        try:return event.widget.winfo_toplevel() is self
        except (AttributeError,tk.TclError):return False
    def key_down(self,event):
        if not self.in_main_window(event):return
        key=event.keysym.lower()
        if key=='f11':self.toggle_fullscreen();return 'break'
        if key=='m':self.audio.toggle_mute();return 'break'
        if self.state in ('menu','setup','help'):self.menu_key(key);return 'break'
        if self.state=='scene':self.scene_key(key);return 'break'
        if self.race is None:return
        if self.state in ('ready','countdown','racing','paused') and key in ('1','2','3') and self.side.drawer_open:
            self.side.set_tab(int(key)-1);self.refresh_sidebar();return 'break'
        if self.state in ('ready','countdown','racing','paused') and key in ('tab','f2','f3'):
            {'tab':lambda:self.sidebar_button('algorithm'),'f2':self.explorer,'f3':self.build_menu}[key]();return 'break'
        if key in self.release_jobs:self.after_cancel(self.release_jobs.pop(key))
        repeat=key in self.held;self.held.add(key)
        if repeat:return 'break'
        if key in controls.KEYS:self.held_since=time.monotonic();self.fresh=True;self.manual=None
        if key=='return' and self.state=='ready':self.state='countdown'
        elif key=='escape':self.toggle_pause()
        elif self.state=='racing':
            you=self.race.racers[0]
            if key=='space':
                if not self.race.use_nitro(you):self.nitro_denied=self.race.clock
            elif key=='r':self.race.refuel(you)
            elif key in ('q','e'):
                at=you.vertex if you.target is None else you.target
                current=self.manual[1] if self.manual and self.manual[0]==at else None
                pick=controls.cycle_road(self.race,you,self.roads,at,current,1 if key=='e' else -1)
                self.manual=None if pick is None else (at,pick)
        return 'break'
    def key_up(self,event):
        # wait a moment: held keys send fake release/press pairs on some systems
        if not self.in_main_window(event):return
        key=event.keysym.lower()
        def release():self.held.discard(key);self.release_jobs.pop(key,None)
        self.release_jobs[key]=self.after(40,release)
    def focus_lost(self,event):
        if event.widget is self:
            self.held.clear()
            if self.focus_displayof() is None and self.state in ('racing','countdown'):self.toggle_pause()
    def toggle_pause(self):
        if self.state in ('racing','countdown'):self.paused_from=self.state;self.state='paused';self.audio.pause()
        elif self.state=='paused':self.state=self.paused_from;self.canvas.focus_set();self.audio.resume()
        self.held.clear()
    def wanted(self):
        """Held direction, once it has settled."""
        if time.monotonic()-self.held_since<SETTLE:return None
        return controls.direction(self.held)
    def player_choice(self,race,r):
        want=self.wanted()
        if want is None:return None
        if self.manual and self.manual[0]==r.vertex:      # road picked with Q / E
            nxt=self.manual[1]
            if any(v==nxt for v,_ in race.usable(r)):self.manual=None;return nxt
        return controls.pick_road(race,r,self.roads,want,self.came_from)
    # ---------------------------------------------------------------- main loop
    def loop(self):
        now=time.monotonic();dt=min(0.1,now-self.last_tick);self.last_tick=now
        if self.state=='countdown':
            self.countdown-=dt;n=max(1,min(3,int(self.countdown)+1))
            if self.countdown<=0:self.state='racing';self.audio.sfx('go')
            elif n!=self.cd_shown:self.cd_shown=n;self.audio.sfx('countdown')
        elif self.state=='racing':
            you=self.race.racers[0];want=self.wanted()
            if self.fresh and want:
                if controls.wants_turn_back(you,self.roads,want) and self.race.turn_back(you):self.came_from=None
                self.fresh=False
            if you.target is not None:self.came_from=you.vertex
            self.race.update(dt,self.player_choice)
            self.collect_news();self.refresh_fuel_plan()
            self.audio.gallop(not you.done and you.target is not None and you.stop_left<=0,you.nitro_left>0)
            self.tracker.update(self.race)
            if you.done or self.race.over:self.finish_race();return      # the results pages take over the whole window
        self.audio.update()
        self.draw()
        self.side.tick(dt)
        if now-self.hud_time>0.2 or self.tracker.changed:self.refresh_sidebar();self.hud_time=now
        self.loop_job=self.after(16,self.loop)
    def watch_player(self):
        you=self.race.racers[0];self.watch=(you.nitro_left,you.nitro,you.fuel,you.lap,you.next_cp)
    def collect_news(self):
        """Turn new race messages into sidebar events, and the player's own changes into pop-up words."""
        race=self.race;you=race.racers[0];now=race.clock
        for when,message in race.messages[self.seen:]:
            parsed=screens.parse_event(message)
            if parsed:
                kind,head,where=parsed
                self.events=(self.events+[(when,kind,head,sb.event_where(self.track,kind,where),head in sb.END_TITLES)])[-6:]
            elif not message.startswith('Ignored'):self.news=(self.news+[(when,message)])[-3:]
        self.seen=len(race.messages)
        boost,nitro,fuel,lap,cp=self.watch;pop=None
        if fuel>=25>you.fuel:pop='low'
        if you.fuel>fuel+1:pop='fuel';self.audio.sfx('refuel')
        if you.nitro>nitro:pop='pickup';self.audio.sfx('nitro_pickup')
        if you.nitro_left>boost:self.audio.sfx('nitro')
        for r in race.racers:
            if r.boosts>self.boost_seen[r.id]:                   # someone just fired nitro: cut-in and voice line
                self.boost_seen[r.id]=r.boosts;self.audio.voice(r.sprite)
                self.cutin=(now,r.id)
        if you.next_cp>cp or you.lap>lap:self.audio.sfx('checkpoint')
        if you.lap>lap and you.lap==race.laps-1:pop='lap'
        if pop:self.popup=(now,pop)
        self.watch_player()
    def refresh_fuel_plan(self):
        """Re-run the refuelling DP only when the player's situation or the road conditions change."""
        you=self.race.racers[0];key=advisor.state_key(self.race,you)
        if key!=self.fuel_key:self.fuel_key=key;self.fuel_plan=advisor.advise(self.race,you)
    def fuel_plan_text(self):
        plan=self.fuel_plan;n=len(plan['stops'])
        if plan['status']=='none':return 'FUEL PLAN: NONE FOUND - REFUEL WHEN YOU CAN'
        if not n:text='NO STOP NEEDED WITHOUT NITRO'
        else:text=f'{n} STOP{"S" if n>1 else ""} LEFT'
        return f'FUEL PLAN: {text}'+(' (TIGHT)' if plan['status']=='tight' else '')
    def nitro_text(self):
        race=self.race;you=race.racers[0];why=race.nitro_block(you)
        if why=='active':return f'BOOST {you.nitro_left:.1f}s'
        if why=='empty':return 'NO NITRO CHARGES'
        if why=='cooldown':return f'NITRO COOLDOWN {you.nitro_cooldown:.0f}s'
        if why=='busy':return f'NITRO LOCKED: {race.nitro_user().name.upper()} IS BOOSTING'
        return 'NITRO READY'
    def cutin_image(self,r):
        tw,th=screens.toast('block','','X').size;size=screens.snap(self.zoom,2)      # exactly the size of a race notification
        return self.photo(cutin.banner(r.sprite,round(tw*size),round(th*size)))
    def cutin_active(self):
        return bool(self.cutin) and self.race.clock-self.cutin[0]<CUTIN_TIME
    def draw_cutin(self):
        """The boosting rider's face sits in the notification column (top right) at the notification size, so it never covers the map."""
        if not self.cutin or self.state not in ('racing','paused'):return
        age=self.race.clock-self.cutin[0]
        if age>=CUTIN_TIME:return
        image=self.cutin_image(self.race.racers[self.cutin[1]])
        away=max(0.0,1-age/CUTIN_SLIDE)**2+max(0.0,1-(CUTIN_TIME-age)/CUTIN_SLIDE)**2   # slides in from the right and back out
        self.canvas.create_image(self.mw+away*image.width(),2,image=image,anchor='ne',tags='live')
    def finish_race(self):
        self.race.run_out();self.state='finished';self.results=self.race.standings();self.audio.gallop(False);self.audio.play_music('results')
        index=self.circuit.get()
        if self.championship_mode:
            rows=self.champ.award(self.results,index,self.track.name)
            self.safely(champ_mod.save_championship,self.champ)         # progress is saved after every stage
        else:
            rows=[dict(id=r.id,name=r.name,pos=i,time=r.time,finished=r.finished,dnf=r.dnf,pts=0,bonus=0,before=0,after=0) for i,r in enumerate(self.results,1)]
        champ_mod.record_stage(self.hall,self.track.name,rows);self.safely(champ_mod.save_hall,self.hall)
        self.show_results(rows)
    def safely(self,fn,*args):
        """Saving must never crash the game (read-only folder, full disk ...)."""
        try:fn(*args)
        except OSError:pass
    # ---------------------------------------------------------------- full-screen pages (src/ui/scenes.py)
    def scene_size(self):
        n=max(1,round(self.screen_h/360));return n,self.screen_w//n,self.screen_h//n
    def logical_map(self,index):
        """The circuit picture at art-pixel size (350 x 300), for the stage intro and the results backdrop."""
        key=(index,self.seed)
        if key not in self.map_cache:
            track=make_track(index,self.seed);path=os.path.join(tempfile.gettempdir(),f'src_map_{index}_{self.seed}.png')
            render_background.render(track,THEMES[index],out=path,bolts=False)
            with Image.open(path) as im:self.map_cache[key]=im.convert('RGB').resize((350,300),Image.NEAREST)
        return self.map_cache[key]
    def open_scene(self,scene,handler,settled=False):
        """Show a scene full-window.  handler(button key) runs when a button is used.  settled=True skips its entrance animation."""
        self.clear();self.state='scene';self.scene=scene;self.scene_handler=handler
        self.scene_n=self.scene_size()[0]
        c=self.scene_canvas=tk.Canvas(self,width=self.screen_w,height=self.screen_h,bg=BG,highlightthickness=0);c.pack(fill='both',expand=True)
        c.bind('<Motion>',self.scene_move);c.bind('<Button-1>',self.scene_click);c.focus_set()
        default=getattr(scene,'default',None)
        self.scene_sel=len(scene.buttons)-1 if default is None else default
        self.scene_t0=time.monotonic()-(scene.done_at()+1.0 if settled else 0.0)
        self.scene_item=None;self.scene_dirty=True;self.scene_loop()
    def scene_loop(self):
        if self.state!='scene':return
        sc=self.scene;t=time.monotonic()-self.scene_t0
        if self.scene_dirty or sc.animating(t):
            img=sc.render(t,self.scene_sel);n=self.scene_n
            big=img.resize((img.width*n,img.height*n),Image.NEAREST)
            if self.scene_item is None:
                self.scene_photo=ImageTk.PhotoImage(big);self.scene_item=self.scene_canvas.create_image(0,0,image=self.scene_photo,anchor='nw')
            else:self.scene_photo.paste(big)
            self.scene_dirty=False
        self.loop_job=self.after(33,self.scene_loop)
    def scene_skip(self):
        """Any key or click finishes the entrance animation first.  True if there was one to finish."""
        sc=self.scene;t=time.monotonic()-self.scene_t0
        if sc.done_at() and t<sc.done_at()-0.3:
            self.scene_t0=time.monotonic()-sc.done_at()-0.5;self.scene_dirty=True;return True
        return False
    def scene_select(self,i):
        if i is not None and i!=self.scene_sel:self.scene_sel=i;self.scene_dirty=True;self.audio.sfx('menu_move')
    def scene_key(self,key):
        sc=self.scene;n=len(sc.buttons)
        if self.scene_skip():return
        hook=getattr(sc,'on_key',None)
        if hook:
            r=hook(key)
            if r is True:self.scene_dirty=True;self.audio.sfx('menu_move');return
            if r:self.audio.sfx('menu_confirm');self.scene_handler(r);return
        if key in ('return','kp_enter','space') and n:self.scene_press(self.scene_sel)
        elif key in ('a','left','w','up') and n:self.scene_select((self.scene_sel-1)%n)
        elif key in ('d','right','s','down') and n:self.scene_select((self.scene_sel+1)%n)
        elif key=='escape':
            for i,b in enumerate(sc.buttons):
                if b['key'] in ('menu','back'):self.scene_press(i);break
    def scene_move(self,event):
        i=self.scene.button_at(event.x//self.scene_n,event.y//self.scene_n)
        if i is not None:self.scene_select(i)
    def scene_click(self,event):
        if self.scene_skip():return
        x,y=event.x//self.scene_n,event.y//self.scene_n;hook=getattr(self.scene,'on_click',None)
        if hook:
            r=hook(x,y)
            if r is True:self.scene_dirty=True;self.audio.sfx('menu_move');return
            if r:self.audio.sfx('menu_confirm');self.scene_handler(r);return
        i=self.scene.button_at(x,y)
        if i is not None:self.scene_sel=i;self.scene_press(i)
    def scene_press(self,i):
        self.audio.sfx('menu_confirm');self.scene_handler(self.scene.buttons[i]['key'])
    # ---- championship flow: intro -> race -> results -> (breakdown) -> standings -> intro ... -> champion
    def start_championship(self):
        """A new championship always starts from nothing: no old points, no old history."""
        self.champ=Championship(self.seed,self.preset.get(),'Normal');self.championship_index=0;self.circuit.set(0)
        self.show_stage_intro()
    def show_stage_intro(self):
        idx=self.championship_index;c=self.champ;n,lw,lh=self.scene_size()
        head,detail=champ_mod.stakes(c.entries,0,c.stages_left,c.bonus)
        scene=scenes.StageIntroScene(lw,lh,idx+1,champ_mod.STAGES,CIRCUITS[idx],self.logical_map(idx),c.entries,
                                     [c.stage_winner(i) for i in range(c.race_no)],head,detail,c.difficulty,locked=idx>0)
        self.audio.play_music('menu');self.open_scene(scene,self.intro_action)
    def intro_action(self,key):
        if key=='ride':self.begin_race(True)
        elif key=='save':self.safely(champ_mod.save_championship,self.champ);self.build_menu()
        elif key.startswith('diff:'):
            self.champ.difficulty=key[5:];keep=self.scene_sel;self.show_stage_intro();self.scene_sel=keep
    def show_results(self,rows,settled=False):
        n,lw,lh=self.scene_size();idx=self.circuit.get()
        if self.championship_mode:
            primary=('next','CROWN THE CHAMPION' if self.champ.complete else 'NEXT STAGE','pink')
            text=f'STAGE {idx+1} {self.track.name}'
        else:primary=('rematch','REMATCH','pink');text=f'QUICK RACE {self.track.name}'
        self.results_rows=rows
        scene=scenes.ResultsScene(lw,lh,rows,text.upper(),self.logical_map(idx),primary,show_points=self.championship_mode)
        self.open_scene(scene,self.results_action,settled)
    def results_action(self,key):
        if key=='breakdown':self.show_breakdown()
        elif key=='menu':self.build_menu()
        elif key=='rematch':self.begin_race(False)
        elif key=='next':
            if self.champ.complete:self.show_champion()
            else:self.show_standings()
    def show_breakdown(self):
        n,lw,lh=self.scene_size();race=self.race
        aw={k:(v[0].id,v[0].name,v[1]) for k,v in stats.awards(race).items() if v}
        podium=[(r.id,r.sprite) for r in race.standings()[:3]]
        ride=stats.ride_report(race,0,self.initial_stops)
        self.open_scene(scenes.BreakdownScene(lw,lh,podium,aw,ride,race.g),lambda key:self.show_results(self.results_rows,settled=True))
    def show_standings(self):
        n,lw,lh=self.scene_size();c=self.champ
        ranked,steps=c.ranking_trace()
        self.open_scene(scenes.StandingsScene(lw,lh,c.race_no,c.stages[-1]['rows'],list(c.entries.values()),ranked,steps,c.bonus),self.standings_action)
    def standings_action(self,key):
        if key=='next':
            self.championship_index+=1;self.circuit.set(self.championship_index);self.show_stage_intro()
    def show_champion(self):
        n,lw,lh=self.scene_size();c=self.champ
        champ_mod.record_champion(self.hall,c);self.safely(champ_mod.save_hall,self.hall);champ_mod.clear_save()
        self.open_scene(scenes.ChampionScene(lw,lh,c.ranking(),c.ranking()[0]['wins']),self.champion_action)
    def champion_action(self,key):
        if key=='new':self.start_champ()
        elif key=='records':self.show_records()
    def show_records(self):
        n,lw,lh=self.scene_size();saved=champ_mod.load_championship()
        shown=self.champ if self.champ.stages else saved
        self.hall=champ_mod.load_hall()
        self.open_scene(scenes.RecordsScene(lw,lh,shown,self.hall,saved,CIRCUITS[:3]),self.records_action)
    def records_action(self,key):
        if key=='continue':
            saved=champ_mod.load_championship()
            if saved is None:self.build_menu();return
            self.champ=saved;self.seed=saved.seed;self.preset.set(saved.preset);self.championship_index=saved.race_no;self.circuit.set(saved.race_no)
            self.show_stage_intro()
        elif key=='menu':self.build_menu()
    # ---------------------------------------------------------------- drawing
    def node_point(self,vid):
        for e in self.track.edges.values():
            if e.u==vid:return self.roads[e.id][0]
            if e.v==vid:return self.roads[e.id][-1]
        return (0,0)
    def rider_position(self,r):
        if r.target is None:return self.node_point(r.vertex),(0,0)
        return controls.point_along(controls.road_from(self.roads,r.edge,r.vertex),r.progress)
    def words(self,x,y,text,size=11,colour='white',anchor='center'):
        for dx,dy in ((-2,0),(2,0),(0,-2),(0,2)):
            self.canvas.create_text(x+dx,y+dy,text=text,fill='#101018',font=('Arial',size,'bold'),anchor=anchor,justify='center',tags='live')
        self.canvas.create_text(x,y,text=text,fill=colour,font=('Arial',size,'bold'),anchor=anchor,justify='center',tags='live')
    def cross(self,x,y,s,colour):
        for d in (1,-1):self.canvas.create_line(x-s,y-s*d,x+s,y+s*d,fill=colour,width=4,tags='live')
    def hurdle(self,e):
        c=self.canvas;z=self.zoom;(x,y),(dx,dy)=controls.point_along(self.roads[e.id],0.5)
        L=(dx*dx+dy*dy)**0.5 or 1;nx,ny=-dy/L,dx/L
        if ny>0:nx,ny=-nx,-ny
        ends=[(x+nx*s*15*z,y+ny*s*15*z) for s in (-1,1)]
        for px,py in ends:c.create_line(px,py+3,px,py-15*z,fill='#101018',width=5,tags='live')
        (ax,ay),(bx,by)=ends
        for lift in (6,13):
            c.create_line(ax,ay-lift*z,bx,by-lift*z,fill='#101018',width=6,tags='live')
            c.create_line(ax,ay-lift*z,bx,by-lift*z,fill='#ffffff',width=3,tags='live')
            c.create_line(ax,ay-lift*z,bx,by-lift*z,fill='#e0302a',width=3,dash=(5,5),tags='live')
    def draw(self):
        c=self.canvas;c.delete('live');race=self.race;you=race.racers[0];z=self.zoom
        # live road conditions
        for e in self.track.edges.values():
            pts=self.roads[e.id];flat=[v for p in pts for v in p];(mx,my),_=controls.point_along(pts,0.5)
            if e.status=='Blocked':c.create_line(*flat,fill='#ff2b3d',width=max(5,round(6*z)),dash=(6,4),tags='live');self.cross(mx,my,9*z,'#ff2b3d')
            else:
                if e.status=='Restricted':c.create_line(*flat,fill='#ff9a1f',width=max(4,round(5*z)),dash=(4,4),tags='live');self.words(mx,my-12,'SLOW',9,'#ffb347')
                if race.events.kinds_on(e.id,('oil',)):c.create_oval(mx-13*z,my-7*z,mx+13*z,my+7*z,fill='#18101f',outline='#8a5cc4',width=2,tags='live');self.words(mx,my+14,'OIL',8,'#d3a6ff')
        for v in self.track.vertices.values():
            if v.type in ('FuelStation','NitroPickup'):
                x,y=self.node_point(v.id)
                if not v.active:
                    if v.type=='FuelStation':self.cross(x,y-6,9*z,'#777f8c')
                    continue
                if v.id in you.collected:continue
                if v.id==race.booster:c.create_oval(x-22*z,y-26*z,x+22*z,y+12*z,outline='#fff36b',width=3,tags='live')
                if v.active and v.id in race.dp_plan['items'] and v.id not in you.collected:self.words(x+17*z,y+6,'*',16,'#fff36b')
        # nitro pickups: shown only while you can still take them (gone once picked up, back next lap)
        for v in self.track.vertices.values():
            if v.type=='NitroPickup' and v.active and v.id not in you.collected:
                x,y=self.node_point(v.id)
                c.create_image(x,y+2*render_background.SCALE*z,image=self.bolt,anchor='s',tags='live')
        # the refuelling DP's next recommended station
        if not you.done and self.fuel_plan['stops']:
            x,y=self.node_point(self.fuel_plan['stops'][0])
            c.create_oval(x-22*z,y-26*z,x+22*z,y+12*z,outline='#5fd0ff',width=3,dash=(6,3),tags='live')
            self.words(x,y-36*z,'REFUEL HERE',10,'#8fe0ff')
        # hurdles: a striped fence across the road
        for e in self.track.edges.values():
            if race.events.base[e.id][3]:self.hurdle(e)
        # next checkpoint
        if not you.done:
            x,y=self.node_point(race.goal(you));pulse=3*((time.monotonic()*2)%1)
            rx,ry=24*z,16*z
            c.create_oval(x-rx-pulse*2,y-ry-pulse,x+rx+pulse*2,y+ry+pulse,outline='#ffe14d',width=3,tags='live')
            self.words(x,y+ry+12,'NEXT' if race.goal(you) else 'FINISH LINE',10,'#ffe14d')
        # the road you would take next (held keys, or a Q / E selection)
        want=controls.direction(self.held)
        if not you.done and (want or self.manual):
            at=you.vertex if you.target is None else you.target
            came=you.vertex if you.target is not None else self.came_from
            if self.manual and self.manual[0]==at:choice=self.manual[1]
            else:
                keep=you.vertex;you.vertex=at
                choice=controls.pick_road(race,you,self.roads,want,came);you.vertex=keep
            edge=None if choice is None else self.track.edge_between(at,choice)
            if edge is not None:
                pts=controls.road_from(self.roads,edge,at)
                c.create_line(*[v for p in pts for v in p],fill='#ffffff',width=max(3,round(4*z)),dash=(2,6),tags='live')
        # riders, drawn back to front, with Johnny on top of ties. Each rider keeps its own lane (controls.LANES),
        # a quarter of the road's width apart, so riders on the same road never ride on the same line.
        sk=RIDER_SCALE/0.8                                              # sprite size relative to the sizes the offsets below were tuned for
        self.draw_route();placed=[]
        for r in race.racers:
            (x,y),heading=self.rider_position(r)
            self.facing[r.id]=sprites.facing(heading,self.facing[r.id])
            width=render_background.ROAD_SURFACE if r.target is None else render_background.road_width(r.edge)
            lane=width*render_background.SCALE*z/render_background.LANES
            if r.target is None:x+=controls.LANES[r.id]*lane*2.6         # waiting at a junction: spread out along it
            else:
                dx,dy=controls.lane_shift(heading,controls.LANES[r.id],lane,r.progress);x+=dx;y+=dy
            placed.append((y,r.id==0,r.id,x,r))
        for y,_,rid,x,r in sorted(placed,key=lambda p:p[:3]):
            anim=sprites.animation(r);frames=self.images[rid][(anim,self.facing[rid])]
            frame=frames[int(race.clock*sprites.FPS[anim]+rid*2)%len(frames)]
            c.create_oval(x-18*z*sk,y-5*z*sk,x+18*z*sk,y+5*z*sk,fill=COLOURS[rid],outline='#101018',stipple='gray50',tags='live')
            if r.nitro_left>0:
                for j in range(3):c.create_line(x+(-20+j*20)*sk,y+4,x+(-26+j*20)*sk,y+12,fill='#ffb02e',width=3,tags='live')
            c.create_image(x,y+6*z*sk,image=frame,anchor='s',tags='live')
        # name plates go on top of every horse
        rank={r.id:i for i,r in enumerate(race.standings(),1)};size=screens.snap(0.68*z,2)
        taken=[];plates=[]
        for y,_,rid,x,r in sorted(placed,key=lambda p:p[2]):           # Johnny keeps the lowest spot
            bob=3*(int(time.monotonic()*4)%2) if r.human else 0
            plate=screens.nameplate('YOU' if r.human else r.name.upper(),RIDER_COLOURS[rid],r.human,rank[rid],bob)
            half,tall=plate.width*size/2-4,(plate.height-9)*size;foot=y-46*z*sk
            x=min(max(x,half+6),self.mw-half-6)                        # keep the plate on the map
            while True:                                                # lift a plate that would cover another
                clash=next((t for t in taken if abs(t[0]-x)<t[1]+half and foot-tall<t[3] and foot>t[2]),None)
                if clash is None:break
                foot=clash[2]-1
            taken.append((x,half,foot-tall,foot));plates.append((plate,x,foot))
        for plate,x,foot in reversed(plates):self.stamp_live(plate,x,foot+3*size,size,'s')
        self.draw_cutin();self.draw_hud()
    def stamp_live(self,img,x,y,scale,anchor='center'):
        self.canvas.create_image(x,y,image=self.photo(img,scale),anchor=anchor,tags='live')
    def draw_hud(self):
        race=self.race;you=race.racers[0];w,h,z=self.mw,self.mh,self.zoom
        size=screens.snap(z,2)
        lap,seconds,fuel=min(you.lap+1,race.laps),round(you.time,1),round(max(0.0,you.fuel)/100,2)
        hud=self.hud_photo((lap,race.laps,seconds,fuel,you.nitro,size),lambda:screens.ui.hud_panel(lap,race.laps,seconds,fuel,you.nitro),size)
        self.canvas.create_image(2,2,image=hud,anchor='nw',tags='live')
        if not you.done:
            denied=self.nitro_denied is not None and race.clock-self.nitro_denied<1.2
            self.words(24,186*size,self.nitro_text(),13 if denied else 11,'#ff6b6b' if denied else GOLD,'w')
            self.words(24,186*size+22,self.fuel_plan_text(),11,'#8fe0ff','w')
            if you.pit_requested:self.words(24,186*size+44,'PIT AT NEXT STATION',11,GOLD,'w')
        if self.state in ('racing','paused','countdown'):self.draw_news()
        if self.state=='ready':
            size=screens.snap(0.9*z,2)
            self.stamp_live(screens.banner('GET READY','PRESS ENTER TO START'),w/2,h*0.28,size)
            self.stamp_live(screens.controls_board(),w/2,h*0.53,size)
            picks=lambda plan:', '.join(map(str,plan['items'])) or 'NONE'
            rows=(('SUGGESTED NITRO PICKUPS (*)','','gold'),('DP PLAN',picks(race.dp_plan),'cream'),('GREEDY PLAN',picks(race.greedy_plan),'cream'),
                  ('REFUEL DP (NO NITRO)',f'{len(self.fuel_plan["stops"])} STOPS' if self.fuel_plan['status']!='none' else 'NO PLAN','cream'))
            self.stamp_live(screens.info_board(rows),w/2,h*0.82,size)
        elif self.state=='countdown':
            self.stamp_live(screens.countdown(str(max(1,min(3,int(self.countdown)+1)))),w/2,h/2,screens.snap(z,2))
        elif self.state=='paused':
            self.stamp_live(screens.banner('PAUSED','PRESS ESC TO RESUME','teal'),w/2,h/2,screens.snap(z,2))
        else:
            if race.clock<0.8:self.stamp_live(screens.countdown('GO!'),w/2,h/2,screens.snap(z,2))
            if not you.done and you.status=='Waiting':
                hint='Press R to refuel' if race.station_here(you) else 'Hold a direction to ride'
                if not race.usable(you):hint='No usable road: refuel or wait'
                self.words(w/2,h-18,hint,12)
    def draw_news(self):
        """Other race messages and the player's pop-up words (road events now show in the sidebar)."""
        race=self.race;w,h,z=self.mw,self.mh,self.zoom;now=race.clock
        size=screens.snap(z,2)
        recent=[m for t,m in self.news if now-t<3.5]
        for i,m in enumerate(recent):self.words(w/2,h*0.23+i*20,m,11,'#ffe9a8')
        if self.popup and now-self.popup[0]<1.4:
            when,key=self.popup;rise=min(1.0,(now-when)/1.4)*26*z
            self.stamp_live(screens.pop(*screens.POPS[key]),w/2,h*0.34-rise,screens.snap(z,2))
    # ---- Route Planner and Algorithm Lab pages (src/ui/algo_scenes.py, lab_scene.py): the same algorithms the race uses
    def algo_context(self,index):
        key=(index,self.seed)
        if key not in self.algo_cache:
            track=make_track(index,self.seed)
            self.algo_cache[key]=algo_scenes.Context(index,CIRCUITS[index],self.seed,THEMES[index],track,
                render_background.road_points(track,THEMES[index]),self.logical_map(index))
        return self.algo_cache[key]
    def open_algo(self,page,states=None):
        """page 'planner' or 'lab'.  states keeps each page's settings when switching page or circuit."""
        self.algo_states=states if states is not None else getattr(self,'algo_states',{})
        _,lw,lh=self.scene_size();ctx=self.algo_context(self.circuit.get())
        cls=algo_scenes.PlannerScene if page=='planner' else lab_scene.LabScene
        old=self.algo_states.get(page)
        if old is not None and old.get('seed')!=self.seed:old=None
        scene=cls(lw,lh,ctx,old if old is None else old['state'])
        self.algo_states[page]=dict(seed=self.seed,state=scene.state)
        self.open_scene(scene,lambda k:self.algo_action(page,k),settled=True)
    def algo_action(self,page,key):
        if key=='back':self.build_menu()
        elif key in ('planner','lab'):self.open_algo(key)
        elif key.startswith('circuit:'):
            self.circuit.set((self.circuit.get()+int(key[8:]))%len(CIRCUITS));self.open_algo(page)
    def explorer(self):
        if self.state in ('ready','racing','countdown','paused'):return self.route_toggle()
        self.open_algo('planner')
    def lab(self):self.open_algo('lab')
    def route_toggle(self):
        """F2 / ROUTE PLAN in a race: off -> the race's objective -> each other objective -> off.  Never pauses the race."""
        order=[self.race.preset]+[p for p in planner.PRESETS if p!=self.race.preset]
        if not self.route_on:self.route_on=True;self.route_preset=order[0]
        else:
            i=order.index(self.route_preset)+1
            if i>=len(order):self.route_on=False;self.route_preset=None
            else:self.route_preset=order[i]
        self.route_key=None;self.refresh_route()
    def refresh_route(self):
        """Replan the player's next leg only when the advisor's state key (or the objective) changes, as the fuel plan does."""
        if not self.route_on:return
        you=self.race.racers[0];key=(advisor.state_key(self.race,you),self.route_preset)
        if key!=self.route_key:self.route_key=key;self.route_leg=planner.live_leg(self.race,you,self.route_preset)
    def draw_route(self):
        """Dashed gold line along the planned route, plus a chip saying what it costs."""
        if not self.route_on or not self.route_leg:return
        self.refresh_route();leg=self.route_leg;info=leg['dijkstra']['info'];c=self.canvas;z=self.zoom
        if not leg['reachable'] or not info:
            self.words(self.mw/2,24,'ROUTE: NO OPEN ROAD TO THE NEXT CHECKPOINT',11,'#ff6b6b');return
        for a,b in zip(info['path'],info['path'][1:]):
            e=self.track.edge_between(a,b)
            if e is None:continue
            flat=[v for pt in controls.road_from(self.roads,e,a) for v in pt]
            c.create_line(*flat,fill='#101018',width=max(6,round(7*z)),tags='live')
            c.create_line(*flat,fill='#ffd23f',width=max(3,round(4*z)),dash=(8,5),tags='live')
        name=leg['preset'].upper();alt=sum(1 for p in leg['presets'] if p[2])
        self.words(self.mw/2,24,f'ROUTE {name}: {info["roads"]} ROADS, {info["fuel"]:.0f} FUEL, {info["time"]:.0f}S',11,'#ffd23f')
        self.words(self.mw/2,42,'F2 NEXT OBJECTIVE'+(f'  ({alt} OF 3 PICK OTHER ROADS)' if alt else ''),9,'#cfd6ff')
    def sample_records(self):return [{'id':i,'name':f'Racer {i}','points':p,'wins':w,'position_sum':s,'best_lap':b} for i,(p,w,s,b) in enumerate([(25,1,1,42),(18,0,2,45),(25,1,1,43),(12,0,4,39),(18,1,2,44)])]
    def dashboard(self):self.show_records()

if __name__=='__main__':App().mainloop()