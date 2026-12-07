# Motion script reference

A motion script is a plain JSON file. The built-in emotions in [`emotions/`](../emotions) are written in exactly this format, so they make good templates.

Play one: `python buddy.py play path/to/file.json`  -  Record one: `python buddy.py record path/to/file.json`

## File layout

```json
{
  "name": "my_move",
  "kind": "motion",
  "description": "One line about what it does",
  "led": {"color": "warm"},
  "steps": [ ... ]
}
```

| Key | Required | Meaning |
|---|---|---|
| `steps` | yes | The list of things to do, in order. |
| `name` | no | Used for the video caption and output file names. |
| `kind` | no | `emotion`, `gesture` or `motion`. Only changes how `python buddy.py emotions` groups it. |
| `description` | no | Shown by `python buddy.py emotions`. |
| `led` | no | LED at the start. Every script starts from a warm steady light unless it says otherwise. |
| `note` | no | A comment for humans (JSON has no comments, so use this). |

Any other key is rejected with a message that lists the valid ones, so typos are caught.

## Joints

All angles are **degrees**. `0` for every joint is the rest pose.

| Joint | Allowed range | Positive means | Typical use |
|---|---|---|---|
| `base_yaw` | -170 to 170 | whole lamp turns to its left | waving, looking around |
| `shoulder` | -50 to 70 | lower arm leans forward | leaning in, recoiling back (negative) |
| `elbow` | -100 to 66 | upper arm folds forward, head dips | bowing, drooping; negative = stretching up and back |
| `wrist` | -67 to 90 | head tips down | nodding, looking down; negative = looking up |
| `head_yaw` | -170 to 170 | head turns to its left | shaking head, glancing |

Values outside a range are clipped and a warning is printed. Some **combinations** can make the lamp's own parts touch (for example a very low droop with the shoulder leaning back). `python buddy.py check` tests the built-in emotions for this. For your own scripts, watch the video: if parts overlap or stop short, adjust the angles.

## Steps

A step is a JSON object with **one action** and optional extras.

### Actions

| Action | Example | Meaning |
|---|---|---|
| `pose` | `{"pose": {"shoulder": 20, "wrist": -10}, "time": 1}` | Move to these absolute angles. Joints you don't list stay put. You can also give all five as a list in the order `[base_yaw, shoulder, elbow, wrist, head_yaw]`. |
| `delta` | `{"delta": {"base_yaw": 25}, "time": 0.3}` | Move *by* these angles from the current pose. Handy for wiggles. |
| `home` | `{"home": true, "time": 1}` | Return to the rest pose. |
| `wait` | `{"wait": 0.5}` | Hold still for 0.5 s (the LED keeps animating). |
| `repeat` | `{"repeat": 3, "steps": [ ... ]}` | Run the inner steps 3 times (1 to 200). Repeats can contain repeats. |
| `emotion` | `{"emotion": "happy", "intensity": 0.5, "speed": 1.2}` | Play a built-in emotion, or another script file (a name or a path), inside this one. |

A step with only an `led` key just changes the LED and takes no time.

### Extras (any step)

| Extra | Meaning |
|---|---|
| `time` | Seconds the move takes. Default **1.0**. Moves shorter than about 0.25 s won't reach their full angle because the servos have weight. |
| `ease` | Shape of the move: `smooth` (default, gentle start and stop), `linear`, `in` (slow start), `out` (fast start, soft landing), `snap` (very fast start, long settle). |
| `led` | Change the LED at the start of this step. See below. |
| `note` | A comment. Ignored. |

## LED

`{"led": {"color": "red", "brightness": 0.8, "pattern": "flicker", "rate": 5, "fade": 0.3}}`

| Key | Values |
|---|---|
| `color` | `warm white yellow orange red pink purple blue cyan green off`, or `[r, g, b]` with each 0 to 1 |
| `brightness` | 0 to 1 |
| `pattern` | `steady`, `breathe` (slow swell), `pulse` (heartbeat flash), `blink` (on/off), `flicker` (irregular, like a flame) |
| `rate` | Pattern speed in cycles per second (default 1) |
| `fade` | Seconds to blend from the previous colour/brightness (default 0.15; `0` = instant, good for flashes) |

Only the keys you give change; the rest carry on from the previous LED setting. A new script or `emotion` always starts from a warm steady light, so one emotion's pattern never leaks into the next.

## Playing with the whole script

| Option | Effect |
|---|---|
| `--speed 2` | Everything twice as fast (durations halve, LED patterns speed up). |
| `--intensity 0.5` | Every angle halved: a subtler version. `1.3` is more dramatic (still limited to the servo ranges). |
| `--no-return` | Don't add the automatic move back to the rest pose at the end. |
| `--loop` | (`play` only) Repeat until the window is closed. |

By default a script that ends away from the rest pose gets a smooth move home appended, so recordings and loops end cleanly.

## Mixing emotions

```json
{"emotion": "surprised", "intensity": 0.6},
{"wait": 0.3},
{"emotion": "happy"}
```

Each nested emotion brings its own LED style and is labelled in the video caption. Emotions can include other emotions up to 6 levels deep.

## Common mistakes

| Error message | Cause |
|---|---|
| `not valid JSON (line N, column M)` | Missing comma between items, or a comma after the last item, or single quotes instead of double quotes. |
| `unknown joint(s) ['neck']` | Use `base_yaw shoulder elbow wrist head_yaw`. |
| `unknown key(s) ['pos']` | Step keys are `pose delta home wait repeat emotion time ease led steps intensity speed note`. |
| `use one action per step` | Put `pose` and `wait` in separate steps. |
| `unknown colour 'magenta'` | Use a listed colour or `[r, g, b]`. |
| `no emotion or script called 'x'` | The message lists every valid name; or pass a path ending in `.json`. |

## Output files (`record`)

`recordings/<name>.csv` has one row every 0.02 s with these columns: `time_s`, `<joint>_rad` x5, `<joint>_deg` x5 (what the simulated servos actually did), `<joint>_target_deg` x5 (what they were commanded), `led_r`, `led_g`, `led_b`. The `_target_deg` columns are the ones to use if you want to send the motion to real servos.
