# Smart Racing Championship

A desktop racing game that doubles as an algorithm visualiser, built for the **Design and Analysis of Algorithms** course project. Four riders race over a road network drawn as a graph. You plan routes, manage fuel and nitro, react to road events, and watch the course algorithms drive the game. Opponents follow fixed, deterministic rules, with no machine learning.

## Team

- **Shaheer Sohail** — 24I-3060
- **Abubakr Ahmed** — 24I-3016

## Quick start

Needs Python 3.10+ with Tkinter (included in the standard Windows installer). Music and sound effects use pygame's mixer (installed by `requirements.txt`); if pygame is missing or there is no audio device the game simply runs silently.

```bash
pip install -r requirements.txt
python run.py
```

On Ubuntu, Tkinter may need: `sudo apt install python3-tk python3-pil.imagetk`

Only the experiment charts need matplotlib: `pip install -r requirements-optional.txt`.

## Screens

| Main menu entry | What it does |
|---|---|
| Start Championship | Three random circuits, points after each race, champion at the end |
| Quick Race | One race: pick a circuit, a route objective and an optional seed |
| Route Planner | Full-window page: the circuit graph with reachable checkpoints, BFS / Dijkstra / A* routes drawn on the map, bounded alternative routes, route costs and a Balanced / Speed / Economy / Safety comparison |
| Algorithm Lab | Full-window page with all 12 algorithm families: step through (or autoplay) the real implementations with live counters |
| Dashboard | Standings, race history and the top three |
| How to Play | Controls and race rules |

### The menu stage

The left half of the menus is a group shot of all four riders (`src/ui/menu_stage.py`, pure Pillow, about 5 ms a frame). Frames are opaque and only redrawn when something changed (6 a second, 20 during a cut), because Tk is slow at blending large alpha images.

Johnny is in front, Gyro and Diego behind him and Hot Pants at the back; Johnny and Gyro face right, Diego and Hot Pants face left.

- **Spotlight.** The highlighted entry picks a rider (keyboard or mouse hover): the rider gets a pulsing "stand" aura and a burst of speed lines in their colour, the others drop behind a screentone shade, and a name plate slams in. Championship = everybody, Quick Race = Johnny, Route Planner = Gyro, Algorithm Lab = Hot Pants, Dashboard = Diego, How to Play = Johnny. In the race set-up the rows do the same. Change the mapping in `MENU_FOCUS` / `SETUP_FOCUS`.
- **Idle tour.** After 6 s without input the spotlight tours the whole cast by itself.
- **ゴゴゴゴ / ドドドド.** Jittering sound-effect columns behind the riders, tinted with the spotlight colour. The two glyphs are baked into the module as bitmaps, so no Japanese font has to be installed. (`ui_theme.sfx()` still exists and draws from a system font.)
- **Intro.** On the first menu of a run the riders gallop in one by one, each with a flash and a name plate. Any input skips it.

## Controls

Menus: W/S select, A/D change a setting, Enter confirm, Esc back (the mouse works too).  
F11 (in the menus) switches between fullscreen and a window.  
Type digits on the race set-up screen to enter a track seed.

| Key | Action |
|---|---|
| Enter | Start the race / next championship race |
| W A S D or arrows (hold) | Ride; at a junction the direction picks the road. Two keys = diagonal |
| Opposite direction (press) | Turn back (not on one-way roads) |
| Q / E, then hold a direction | Pick between roads at the junction |
| Space | Nitro: 1.5x speed, 2x fuel, 4 s |
| R | Refuel at a station, or request a stop at the next one |
| Esc | Pause |
| M | Mute or unmute all sound (works on every screen) |

White dotted line = the road you will take. Yellow ring = next checkpoint. * = suggested pickup.

## Rules and opponents

The frozen race rules are documented at the top of `src/engine/race.py`. In short:

- 2 laps; a lap needs every checkpoint in order and a return to the start. Time limit 420 s.
- Tank 100 units. A refuel buys up to 40 units and takes a 2 s stop at an active station.
- Nitro: up to 3 charges, 1.5x speed and 2x fuel use for 4 s. A hurdle makes its road 36% slower. Only one rider can boost at a time, and each rider has a 20 s cooldown after a boost ends. Opponents do not boost in the first 6 s and wait a few seconds after the lane frees up, so you get the first chance. A nitro pickup disappears once you take it and comes back on your next lap.
- Road events (blockage, shortcut closing, oil spill, speed limit, station outage, nitro booster) come from a min-heap ordered by trigger time, then priority, then insertion order, so every race is deterministic.
- Scoring by finishing position: 25, 18, 15, 12, 10, 8, 6, 4, 2, 1. Equal points are ranked by wins, then lower position sum, then best lap, then racer ID.

Johnny is you. The route and refuelling rules for the three opponents follow the brief (section 4.4). Its table does not say how opponents use nitro, so each has a documented personality (`BOOST_STYLE` in `src/engine/race.py`). Same track + events + start = same behaviour.

| Opponent | Route (brief) | Personality |
|---|---|---|
| Gyro | Fixed main route with stored detours. The stored route is chosen to avoid the roads the other two use (Avoid preset, same Dijkstra). | Calculating: rides his own line, boosts on longer, fairly easy roads. |
| Diego | Designated shortcut whenever open; falls back to the main route if it closes. | Reckless: boosts on harder roads than the others and steps to a nearby nitro pickup (extra distance <= 90) to get more. |
| Hot Pants | Minimum-distance route, recomputed at each junction; heads to the nearest station below 25% fuel. | Patient: keeps her nitro for the last lap. |

Refuelling safety rule (applies to all three): besides the 25% rule, an opponent standing at a station tops up if its fuel cannot reach the next station (or the finish) with a 30% margin; if its next stored road is unaffordable it diverts to the nearest reachable station instead of waiting for ever.

While riding, each rider keeps a lane beside the road so riders on the same road do not draw on top of each other.

## Screen

The game starts fullscreen and sizes itself to the monitor (`src/ui/layout.py`). On a 1920x1080 screen the map is 1260x1080: as tall as the screen, in the original 7:6 shape, with the standings panel in the remaining width. Roads are four lanes wide (dashed dividers; shortcuts stay narrower) and each rider rides in its own lane (`LANES` and `lane_shift` in `src/engine/controls.py`). Riders are drawn about 1.5x larger than before (`RIDER_SCALE` in `src/ui/layout.py`).

## Sound

Audio lives in `src/audio.py` (pygame mixer only; no pygame window). Files are in `assets/music/` (.ogg) and `assets/sounds/` (.wav).

| When | Sound |
|---|---|
| Menus, set-up, How to Play | `menu` music (keeps playing across menus) |
| Race | the circuit's own track: `coastal`, `desert`, `mountain` or `palm_night`, restarted for every race |
| Race complete | `results` music |
| Menu W/S, A/D, hover, Esc | `menu_move`; Enter or click: `menu_confirm` |
| Countdown 3-2-1, then GO | `countdown` x3, then `go` |
| You ride | `gallop` loops while Johnny is moving (louder under nitro), stops at junctions and refuelling stops |
| Space (nitro) | `nitro` |
| Nitro pickup | `nitro_pickup` |
| Refuel | `refuel` |
| Checkpoint, start line, finish | `checkpoint` |
| Esc (pause) | everything pauses and resumes with the race |

Apart from nitro voice lines, only Johnny's actions make sounds, not the opponents'.

When any rider fires nitro, a slanted close-up of their eyes slides in during the race and their voice line plays from `assets/voice/<name>.wav` (`johnny`, `gyro`, `diego`, `hotpants`); the music dips while it plays. A missing file is silent. Portraits come from `assets/potraits/`. The banner recovers their original pixel art (removing JPEG blur), enlarges it with sharp edges and adds colour and light effects. A portrait 600 px wide or more is only cropped and graded. Eye positions are set in `src/ui/cutin.py` (preview with `python -m src.ui.cutin`). Music volumes are matched to each file's loudness; adjust `MUSIC_VOLUME`, `SFX_VOLUME`, `MUSIC_LEVEL` and `SFX_LEVEL` at the top of `src/audio.py`.

## Random tracks

Every race uses a seeded random circuit (`src/core/tracks.py`): about 31-37 junctions and 6-7 hurdles. Checkpoints are spread evenly round the map: the angular order is cut into one group per checkpoint and backtracking places exactly one in each (random within its group). The validator rejects bunched layouts.

Leave the seed box blank for a new track, or type a seed to replay it. The seed is shown during the race. A championship uses one seed and a different layout for each of its three maps. Same map + same seed = same track, events and opponent behaviour.

`algorithms.build_circuit()` keeps the old fixed layouts, used by tests and experiments.

Tuned values for these longer tracks: one shortest-distance lap uses 35 fuel units, time limit 420 s, and a hurdle makes its road 36% slower.

## Where each algorithm is used

| Algorithm | Code | Role in the game |
|---|---|---|
| BFS, DFS | `src/core/algorithms.py` | Route Planner reachability and traversal; DFS also finds bridge roads when generating tracks |
| Dijkstra, A* | `shortest_path`, `checkpoint_route` | Opponent routes and Route Planner comparisons; ordered-checkpoint lap routes when generating and validating tracks |
| Bounded DFS | `alternative_paths` | Alternative routes in the Route Planner (path count and length are capped) |
| 0/1 knapsack DP, greedy | `knapsack_dp`, `greedy_pickups` | Suggested nitro pickups; greedy is the comparison baseline |
| Kruskal MST, backtracking | `src/core/track_generator.py` | Random circuit generation and constraint-based placement of checkpoints (spread evenly round the map), services and hurdles |
| Min-heap | `MinHeapEvents`, `top_k` | Race event queue; top-k leaderboard |
| Merge, quick and heap sort | `algorithms.py` | Dashboard standings and the Lab's sorting comparison; all three share one comparator (`comparator_key`) |
| Refuelling DP | `src/core/refuel_dp.py`, `src/engine/advisor.py` | In-race advice: marks the next station to refuel at (assumes no nitro); also measured in Experiment 3c |

## UI overhaul (race sidebar, results, championship pages)

- **Race sidebar** (`src/ui/sidebar.py`, `src/ui/hud_art.py`): track banner with stage markers, four rider cards that slide on an overtake (fuel bar, nitro squares, cooldown, status, `CP n/12`), road-event banners, a START/FINISH progress strip with gaps, and buttons. Hotkeys: `Tab` algorithm data, `F2` route plan, `F3` menu. The ALGORITHM DATA drawer has three tabs (keys `1`/`2`/`3` or click): EVENTS (event heap, active effects), ROUTES (your next leg by Dijkstra and A*, the same leg under each objective, opponent routes) and PLANS (refuel DP, nitro DP vs greedy). `F2` / ROUTE PLAN draws your planned route as a dashed gold line without pausing the race; press `F2` again to cycle the objective (Balanced, Speed, Economy, Safety), then off. It replans only when the advisor's state changes (a closure, a new checkpoint).
- **Route Planner and Algorithm Lab pages** (`src/ui/algo_scenes.py`, `src/ui/lab_scene.py`; data in `src/engine/planner.py`, `src/engine/lab.py`): both call the game's own algorithms. The Lab replays them through optional `trace=` hooks in `src/core/algorithms.py` that are off during play, so results are identical with tracing on or off (`tests/test_algo_pages.py`). Planner keys: `W/S` row, `A/D` change, `1-4` layers, `Q/E` circuit, `Tab` Algorithm Lab. Lab keys: `W/S` algorithm, `A/D` step, `Space` autoplay, `Q/E` data set, `P` objective, `Z/C` circuit, `Tab` Route Planner.
- **Pages** (`src/ui/scenes.py`, pure Pillow so they test without a window): stage intro, results (FINISH banner, winner spotlight, staggered reveal, counting points), race breakdown (podium, awards, your route vs the shortest), standings with an animated **merge sort**, champion ceremony, records with hall of fame and saved game. Arrow keys / A D / Enter / Esc, or the mouse. Any key skips an entrance animation.
- **Championship** (`src/championship.py`): each new championship starts with fresh points and history. Title-stakes text is only shown when the maths proves it. Progress autosaves after every stage to `saves/` (git-ignored); Records has CONTINUE.
- **Rules unchanged by default.** `BONUS_FASTEST_LAP` (+1 point) is OFF. Difficulty only changes opponent pace (Easy 0.94, Normal 1.00, Hard 1.05); Normal is identical to the documented rules (tested). Check your course brief before enabling the bonus point.
- Fonts are only the game's own: Bitter Black Italic (1-bit) and the 5x7 bitmap font.

## Project structure

```text
run.py                  starts the game
src/
  game.py               Tk window, screens and race loop
  championship.py       championship state, scoring and autosaving
  paths.py              repository paths (assets, data, results)
  audio.py              music and sound effects (pygame mixer; silent if unavailable)
  core/                 algorithms and track generation, no GUI
    algorithms.py       graph model, BFS/DFS, Dijkstra/A*, DP/greedy, Kruskal, heap, sorting
    refuel_dp.py        refuelling dynamic programme
    track_generator.py  procedural circuits and validation
    tracks.py           seeded circuits used by the game
  engine/               race rules and keys, no GUI
    race.py             real-time race engine and opponents
    controls.py         keyboard to road choice
    stats.py            race statistics and result calculations
  ui/                   artwork and Tk glue
    ui_theme.py         pixel-art menus, HUD and text
    ui_screens.py       links the artwork to the game, with caching
    menu_stage.py       the riders' group shot on the menus: auras, spotlight, ゴゴゴ, intro
    sprites.py          rider animation frames
    sidebar.py          race sidebar and rider status cards
    hud_art.py          sidebar and HUD artwork
    scenes.py           results, standings, records and championship pages
    portraits.py        rider portrait processing
    layout.py           fullscreen fitting: map size, panel width, rider scale
    render_background.py  procedural map art (also a command-line tool)
assets/                 fonts/, sprites/, music/ and sounds/
data/                   sample circuit JSON
saves/                  autosaved championship progress (git-ignored)
tests/                  unit and integration tests
experiments/            experiment scripts; results/ holds the committed CSVs and charts
```

## Tests

```bash
python -m unittest discover tests -v
```

The tests need no window. They cover the algorithms, the project-brief test list (graph, routing, resources, events, sorting, MST, backtracking), the refuelling DP, the track generator and headless races. The UI overhaul also includes tests for championship state and scene rendering.

## Experiments

Run from the repository root; each script writes to `experiments/results/`.

```bash
python experiments/run_experiments.py        # experiments 1-5
python experiments/extra_dp_greedy.py        # experiments 3b and 3c
python experiments/astar_heuristic_check.py  # experiment 2b
```

| Experiment | Compares | Results |
|---|---|---|
| 1 | BFS and DFS | `experiment1_bfs_dfs` |
| 2 | Dijkstra and A* | `experiment2_dijkstra_astar` |
| 2b | A* heuristic: admissible and consistent? | `experiment2b_*` |
| 3 | DP and greedy knapsack | `experiment3_dp_greedy` |
| 3b | Greedy counterexamples, DP vs exhaustive, scaling | `experiment3b_*` |
| 3c | Refuelling DP scaling and real circuits | `experiment3c_*` |
| 4 | Event priority queue | `experiment4_event_heap` |
| 5 | Sorting and top-k | `experiment5_sort_topk` |

Timings depend on the machine; rerun the scripts to reproduce them on yours.

## Map art tools

The map pictures are drawn by code. To save one as an image, or to generate a circuit file (run from the repository root):

```bash
python -m src.ui.render_background 0 --out coastal_sprint.png
python -m src.core.track_generator --seed 1 --out circuit.json
```

Both write into the current folder by default, and those default names are git-ignored.

## Assets and Attributions

### Fonts

The menu and HUD use **Bitter**, created by The Bitter Project Authors (2011), under the **SIL Open Font License 1.1**. The licence file is included in `assets/fonts`.

### Rider portraits

The rider portraits in `assets/potraits/` are based on artwork from **Sie (@sie1_sie)**, from the *Steel Ball Run Character Portraits* collection. The portraits were cropped and adapted for use in the game's interface.

Creator page: https://sie1.itch.io/

The original artwork is credited to its creator. Specific redistribution and modification terms for the portrait collection have not been independently confirmed; the portraits are not claimed as original artwork by the project team.

### Voice lines

The voice clips in `assets/voice/` are excerpts from existing **JoJo's Bizarre Adventure** media:

- *JoJo's Bizarre Adventure* anime series.
- *JoJo's Bizarre Adventure: All-Star Battle R*.
- *JoJo's Bizarre Adventure: Eyes of Heaven*.

The clips are used as character voice effects in this fan-made student project. All rights to the original audio and characters remain with their respective copyright holders. The project does not claim ownership of these recordings.

### Rider sprites

The base horse-and-rider sprites in `assets/sprites/` are from **Horse Sprite With Rider Asset Pack** by **Onfe**. The project team edited and adapted these sprites for the game's rider designs and animations.

Source: https://onfe.itch.io/horse-sprite-with-rider-asset-pack

The creator's asset page states that the pack may be used in personal or commercial games, that the sprites may be edited, and that users should credit the creator. The asset pack is free to download. Credit is given here to Onfe for the original base sprites.

The rider designs and edits made by the project team are adaptations of the original assets.

### Music

The **main menu music** is an 8-bit rendition of music originally performed by **Kroi**, sourced from [まつもり / Matsumori](https://www.youtube.com/@MatsumoriMusic).

The **race music** for the different circuits consists of 8-bit renditions sourced from [Musikage](https://www.youtube.com/@nayilinist_official). The original anime music is associated with artists and composers including **Coda, Tommy, Jin Hashimoto, and Yugo Kanno**.

These are fan-made 8-bit arrangements of existing *JoJo's Bizarre Adventure* anime music. The project team does not claim ownership of the original compositions, performances, or arrangements. Credit and rights remain with their respective creators and copyright holders.
