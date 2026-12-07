# Desk Buddy simulator

A physics simulation of the **Desk Buddy lamp** (5 servo joints, built from the real CAD) that you can run on your laptop.
You can watch it act out **15 emotions and gestures**, **program your own movements**, and **save them as videos and joint-angle files**.

![The 15 built-in emotions and gestures](docs/emotions_montage.jpg)

*One frame from each built-in emotion (happy, sad, angry...). The glowing dot is the head LED. Videos of every emotion are in [`docs/videos/`](docs/videos), and [`demo.mp4`](docs/videos/demo.mp4) plays them all in a row.*

**Contents:** [1. Install](#1-install-on-your-laptop-step-by-step) - [2. First run](#2-see-it-move) - [3. Emotions](#3-the-emotions) - [4. Program your own movement](#4-program-your-own-movement) - [5. Record it](#5-record-it) - [6. Cheat sheet](#6-motion-script-cheat-sheet) - [7. Troubleshooting](#7-troubleshooting) - [8. Repo map](#8-whats-in-this-repo)

---

## 1. Install on your laptop (step by step)

These steps are for **Windows**. macOS/Linux notes are at the end of this section.

**Step 1 - Install Python (once).**
Download Python 3.10 or newer from <https://www.python.org/downloads/>. In the installer, **tick "Add python.exe to PATH"** before clicking Install.
Open **PowerShell** (press the Windows key, type `powershell`, Enter) and check:

```powershell
python --version
```

You should see `Python 3.10` or higher. (If Windows opens the Microsoft Store instead, use `py` wherever this guide says `python`.)

**Step 2 - Get the code.** Pick one:

```powershell
git clone https://github.com/Aqid2108/desk-buddy-sim.git
cd desk-buddy-sim
```

*No git?* On the GitHub page click the green **Code** button, then **Download ZIP**, unzip it, and in PowerShell `cd` into the unzipped folder (tip: type `cd ` then drag the folder into the window).

**Step 3 - Make a private Python environment and install the packages.**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Your prompt should now start with `(.venv)`. If PowerShell says *"running scripts is disabled"*, run this once and repeat the activate line:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

> Every time you open a new PowerShell window, `cd` into the folder and run `.\.venv\Scripts\Activate.ps1` again.

**Step 4 - Check that everything works.**

```powershell
python buddy.py check
```

It runs all 15 emotions in the physics engine (no window needed, takes a few seconds). The last line should be **`All good.`**

**macOS / Linux:** same steps, but activate with `source .venv/bin/activate`. On macOS the live window needs `mjpython` instead of `python` (for example `mjpython buddy.py play happy`); everything else is the same.

---

## 2. See it move

```powershell
python buddy.py play happy
```

A MuJoCo window opens and the lamp acts *happy*. **Mouse controls:** left-drag rotates the view, right-drag pans, scroll zooms. Close the window to stop. Add `--loop` to repeat forever.

Try a few more:

```powershell
python buddy.py emotions            # list everything with a one-line description
python buddy.py play sad
python buddy.py play angry --intensity 1.3     # bigger movements
python buddy.py play sleepy --speed 2          # twice as fast
python buddy.py play demo                      # every emotion, one after another
```

---

## 3. The emotions

The lamp has no screen or face, so it shows feelings the way a desk lamp can: **body language** (posture, speed, wiggles) plus the **colour and pattern of the head LED**.

| Name | What the lamp does | LED |
|---|---|---|
| `neutral` | Calm idle, slow breathing sway | warm white, slow breathe |
| `happy` | Perks up, bounces, wiggles its head | yellow, heartbeat pulse |
| `excited` | Big fast swings side to side, like a wagging tail | orange, rapid pulse |
| `curious` | Leans in, tilts and looks left then right | cyan, breathe |
| `sad` | Slow droop, head hangs and turns away, small sigh | dim blue, slow fade in/out |
| `sleepy` | Nods off, jerks awake, nods off again | warm, dims as it falls asleep |
| `surprised` | Recoils and snaps its head up, a little tremble | white flash, then warm |
| `angry` | Lunges forward, head down, shakes side to side | red, flicker |
| `confused` | Head swings left and right, then slumps | purple, pulse |
| `shy` | Turns away, looks down, peeks back, hides again | soft pink, breathe |
| `thinking` | Looks up and aside; turns green when it has an answer | blue pulse, then green |
| `listening` | Leans in, small attentive nods | green, breathe |
| `greeting` *(gesture)* | Perks up, bows, waves hello | yellow |
| `nod_yes` *(gesture)* | Three nods | green |
| `shake_no` *(gesture)* | Three head shakes | orange |

LED patterns available to your own scripts: `steady`, `breathe`, `pulse`, `blink`, `flicker`. Colours: `warm white yellow orange red pink purple blue cyan green off`, or any `[r, g, b]` from 0 to 1.

Every emotion is just a small text file in [`emotions/`](emotions) - open `emotions/happy.json` to see exactly how it's made, and copy it to make your own.

---

## 4. Program your own movement

Three ways, from easiest to most flexible. All of them end up as a **motion script** that you can `play` and `record`.

### A. Edit a motion script (no coding)

1. Copy the starter file:
   ```powershell
   copy motions\my_first_move.json motions\hello.json
   ```
2. Open `motions\hello.json` in any text editor (VS Code, Notepad) and change `"name"` to `"hello"`. It looks like this:
   ```json
   {
     "name": "hello",
     "led": {"color": "cyan"},
     "steps": [
       {"pose": {"shoulder": 15, "wrist": -20}, "time": 1.0},
       {"pose": {"head_yaw": 40}, "time": 0.8},
       {"pose": {"head_yaw": -40}, "time": 1.2},
       {"home": true, "time": 1.2}
     ]
   }
   ```
   Each **step** is one thing the lamp does. `pose` = go to these joint angles (in **degrees**) over `time` seconds. Joints you leave out stay where they are. `home` = return to the rest pose.
3. Watch it:
   ```powershell
   python buddy.py play motions\hello.json
   ```
4. Change a number, save, run it again. If you make a typo the error message tells you which step and what is wrong.

**The five joints and their safe range (degrees):**

| Joint | Range | Positive angle means |
|---|---|---|
| `base_yaw` | -170 to 170 | the whole lamp turns to its left (counter-clockwise from above) |
| `shoulder` | -50 to 70 | the lower arm leans **forward**; negative leans back |
| `elbow` | -100 to 66 | the upper arm folds forward and the head dips down; negative swings it back and up |
| `wrist` | -67 to 90 | the head tips **down**; negative tips it up to look at the ceiling |
| `head_yaw` | -170 to 170 | the head turns to its left; negative turns right |

Angles beyond a range are limited automatically and a warning is printed.

**Things you can put in a step** (full list in [`docs/MOTION_SCRIPTS.md`](docs/MOTION_SCRIPTS.md)):

```json
{"pose": {"shoulder": 20}, "time": 0.8, "ease": "out"}      go to an angle ("ease": smooth | linear | in | out | snap)
{"delta": {"base_yaw": 25}, "time": 0.3}                     move 25 degrees from wherever it is now
{"wait": 0.5}                                                hold still for half a second
{"repeat": 3, "steps": [ ... ]}                              do the steps inside 3 times (waves, nods, shakes)
{"emotion": "happy", "intensity": 0.5}                       play a built-in emotion at half strength, inside your script
{"led": {"color": "red", "pattern": "blink", "rate": 4}}     change the LED (also works inside any pose step)
```

[`motions/wave_then_happy.json`](motions/wave_then_happy.json) is a worked example that uses all of these.

### B. Pose the lamp by hand, then turn it into a script

Good for finding angles by eye instead of guessing numbers.

1. Open the slider tool:
   ```powershell
   python record_angles.py
   ```
2. Drag the **Control** sliders in the right-hand panel to pose the lamp. Press **SPACE** to save the pose. Repeat for each pose in your movement. Close the window when done - the poses are in `poses.json`.
3. Turn the poses into a motion script (1.5 seconds between poses):
   ```powershell
   python buddy.py from-poses poses.json -o motions\my_poses.json --time 1.5
   ```
   *(No poses yet? Try it on the sample: `python buddy.py from-poses examples\poses_example.json -o motions\try.json`)*
4. Play it, and edit the file by hand if you want to tweak timings or add LED colours:
   ```powershell
   python buddy.py play motions\my_poses.json
   ```

`record_angles.py` also still saves every slider movement to `recording.csv` and can replay it with `python record_angles.py --play recording.csv`.

### C. Python

```python
import desk_buddy                      # always import this first
from desk_buddy import compile_script, record

script = {
    "name": "nod_and_glow",
    "led": {"color": "green"},
    "steps": [
        {"repeat": 3, "steps": [
            {"pose": {"wrist": 25}, "time": 0.25},
            {"pose": {"wrist": -5}, "time": 0.25},
        ]},
        {"emotion": "happy", "intensity": 0.7},
    ],
}
motion = compile_script(script)                       # also takes speed=, intensity=
record(motion, mp4="recordings/nod_and_glow.mp4",     # save a video ...
       csv_path="recordings/nod_and_glow.csv")        # ... and the joint angles
```

---

## 5. Record it

Recording runs the same physics **without opening a window** and saves files into `recordings/`:

```powershell
python buddy.py record happy                  # recordings\happy.mp4 + recordings\happy.csv
python buddy.py record motions\hello.json --gif    # also a small looping GIF
python buddy.py record sad --sheet sad.png    # also one picture with 8 frames side by side (quick look)
python buddy.py record demo                   # every emotion in one video
python buddy.py record happy --camera front --size 1280x720 --fps 30
```

| Output | What's inside | Good for |
|---|---|---|
| `name.mp4` | Video from the `face` camera (or `--camera front` / `iso`) with the emotion name on screen. Add `--no-caption` to hide it. | Showing the team, demos, reports |
| `name.csv` | **50 rows per second.** Actual joint angles (`*_rad`, `*_deg`), the angles the servos were **commanded** (`*_target_deg`), and the LED colour (`led_r/g/b`). | Plotting, comparing with the real lamp, feeding real servos |
| `name.gif` | Small looping animation (files can be large) | Chat, slides |
| `--sheet x.png` | Contact sheet of 8 frames | Checking a movement quickly |

The first 11 columns of the CSV match the files `record_angles.py` writes, so `python record_angles.py --play recordings\happy.csv` can replay it too.

**Why `*_deg` and `*_target_deg` differ:** the simulated servos have weight and a limited response speed, like the real ones. A very fast move (under about 0.25 s) won't reach its full angle. If a move looks too small in the video, give it more `time`. `python buddy.py check` shows the worst lag for each emotion.

Rendering takes a few seconds to a minute depending on your graphics hardware. For quick tests use `--size 480x360 --fps 15`.

---

## 6. Motion script cheat sheet

```text
{
  "name": "my_move",                      free text, shows as the video caption
  "description": "what it is",            shows in `python buddy.py emotions`
  "led": {"color": "warm"},               starting LED (optional)
  "steps": [ step, step, ... ]
}

step = ONE of:   pose | delta | home | wait | repeat | emotion
       plus any of:  time (seconds, default 1) | ease | led | note (comment for humans)
```

`python buddy.py play X --speed 2 --intensity 0.5` changes speed and movement size without editing the file. Full reference: [`docs/MOTION_SCRIPTS.md`](docs/MOTION_SCRIPTS.md).

---

## 7. Troubleshooting

| What you see | Fix |
|---|---|
| `python` is not recognised | Reinstall Python and tick **Add python.exe to PATH**, or use `py` instead of `python`. Open a new PowerShell window afterwards. |
| `No module named 'mujoco'` or `'desk_buddy'` | Activate the environment (`.\.venv\Scripts\Activate.ps1`) and run commands from inside the `desk-buddy-sim` folder. |
| PowerShell: *running scripts is disabled* | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, then activate again. |
| The window doesn't open / `GLFWError` / OpenGL error | Update your graphics driver. Over Remote Desktop or in a VM, try on the laptop itself. You can still use `record`, which works without a window. |
| `Could not use that motion script: ... step 3: unknown joint(s) ['neck']` | The message names the step and the problem. Joint names are `base_yaw shoulder elbow wrist head_yaw`. |
| `not valid JSON (line 7, column 3)` | A missing or extra comma. There must be **no comma after the last item** in a list or object, and all names use double quotes. |
| `warning: ... outside the servo range` | You asked for an angle the servo can't reach. It was limited automatically. See the range table above. |
| Video is slow to render | `--size 480x360 --fps 15`. |
| `ffmpeg` / video writer error | `pip install --upgrade imageio-ffmpeg`. |
| The lamp moves but the LED colour doesn't change in the live window | Run `python buddy.py record NAME --still check.png` and look at the picture. If the LED is right there, update MuJoCo (`pip install --upgrade mujoco`). |

---

## 8. What's in this repo

```
buddy.py            the command: emotions | play | record | record-all | from-poses | check
desk_buddy/         the code (lamp.py = model + LED, script.py = motion scripts, player.py = play & record)
emotions/           the 15 built-in emotions and gestures (plain JSON - copy and edit these)
motions/            your own motion scripts (two examples included)
examples/           a sample poses.json for the "pose by hand" workflow
recordings/         where videos and CSVs are saved (not uploaded to git)
docs/               emotion videos, montage picture, motion-script reference
lamp.xml + meshes/  the MuJoCo model of the lamp (from lamp.stp, "Lamp Final V1")
run_demo.py         original demo: sine-wave sweep of all joints
record_angles.py    original slider tool: pose by hand, SPACE saves a pose
tools/make_gallery.py   regenerates docs/videos and the montage
tests/              python -m unittest discover tests -v
```

**What is and isn't simulated.** The model is the 5-joint lamp with position-controlled servos (kp 40, torque limit 2.9 N-m, mass 2.34 kg) and collision shapes, so it can't pass through itself or the floor. It does **not** simulate the face/voice recognition, the Raspberry Pi, or the servo bus. The emotions are posture and light only, designed in simulation and not yet tried on the physical lamp.

**Changes to the original files.**
`lamp.xml`: added a `face` camera, a visual-only LED bulb (`led_glow`) and its material - geometry, joints and mass are unchanged (still 2.339 kg).
`run_demo.py`: the OpenGL backend is now chosen before MuJoCo loads (so headless Linux works), and the render size is 960x720 landscape instead of 720x960 portrait.
`record_angles.py`: unchanged.
