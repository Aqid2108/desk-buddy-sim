"""Motion scripts: a small JSON format for programming lamp movements and LED effects.

A script is a JSON object with a list of "steps". Joint angles are in DEGREES. Example:

    {
      "name": "hello",
      "description": "Perk up and wave",
      "led": {"color": "yellow"},
      "steps": [
        {"pose": {"shoulder": 15, "wrist": -20}, "time": 0.6},
        {"repeat": 2, "steps": [
            {"pose": {"base_yaw": 25}, "time": 0.3},
            {"pose": {"base_yaw": -25}, "time": 0.3}]},
        {"home": true, "time": 1.0}
      ]
    }

Step types (use exactly one per step):
    pose     absolute joint angles, e.g. {"shoulder": 20}. Joints you leave out stay where they are.
    delta    angles relative to the current pose
    home     go back to the rest pose (all joints 0)
    wait     hold still for N seconds
    repeat   run "steps" N times
    emotion  play a built-in emotion or another script file inside this one
Extras that go on any step: "time" (seconds, default 1.0), "ease" (smooth|linear|in|out|snap),
"led" (colour / brightness / pattern / rate / fade), "note" (free text for humans).
"""
import json
import os

import numpy as np

from .lamp import COLORS, JOINTS, ROOT, joint_limits_deg

EMOTION_DIR = os.path.join(ROOT, "emotions")
MOTION_DIR = os.path.join(ROOT, "motions")

EASES = {
    "smooth": lambda u: u * u * u * (u * (6 * u - 15) + 10),   # gentle start and stop (minimum jerk)
    "linear": lambda u: u,
    "in":     lambda u: u * u,                                 # starts slow, ends fast
    "out":    lambda u: 1 - (1 - u) ** 2,                      # starts fast, settles
    "snap":   lambda u: 1 - (1 - u) ** 4,                      # very fast start, long settle
}
PATTERNS = ("steady", "breathe", "pulse", "blink", "flicker")
ACTIONS = ("pose", "delta", "home", "wait", "repeat", "emotion")
STEP_KEYS = set(ACTIONS) | {"time", "ease", "led", "steps", "intensity", "speed", "note"}
HEADER_KEYS = {"name", "description", "kind", "led", "steps", "note"}
MIN_MOVE_S = 0.05
DEFAULT_FADE_S = 0.15


class ScriptError(ValueError):
    """A motion script is malformed. The message says which step and what to change."""


# --- LED -----------------------------------------------------------------------------------------
class Led:
    __slots__ = ("color", "brightness", "pattern", "rate", "fade")

    def __init__(self, color=COLORS["warm"], brightness=1.0, pattern="steady", rate=0.0, fade=DEFAULT_FADE_S):
        self.color, self.brightness, self.pattern, self.rate, self.fade = tuple(color), brightness, pattern, rate, fade


def _pattern_level(pattern, rate, tau):
    """Brightness multiplier 0..1 for an LED pattern, tau seconds after the pattern started (starts at 1)."""
    if pattern == "steady" or rate <= 0:
        return 1.0
    ph = tau * rate
    frac = ph - np.floor(ph)
    if pattern == "breathe":                       # slow swell, 20% to 100%
        return 0.6 + 0.4 * np.cos(2 * np.pi * ph)
    if pattern == "pulse":                         # heartbeat: sharp flash then decay
        return 0.2 + 0.8 * np.exp(-5.0 * frac)
    if pattern == "blink":                         # on/off
        return 1.0 if frac < 0.5 else 0.08
    if pattern == "flicker":                       # irregular, like a candle or a temper
        return 0.6 + 0.4 * (0.5 * np.sin(2 * np.pi * ph + np.pi / 2) + 0.5 * np.sin(2 * np.pi * ph * 2.37 + np.pi / 2))
    return 1.0


def _parse_led(spec, base, where):
    """Merge an "led" spec (dict or colour name) onto the current Led and return a new Led."""
    if isinstance(spec, str):
        spec = {"color": spec}
    if not isinstance(spec, dict):
        raise ScriptError(f"{where}: 'led' must be an object like {{\"color\": \"red\"}} or a colour name")
    bad = set(spec) - {"color", "brightness", "pattern", "rate", "fade"}
    if bad:
        raise ScriptError(f"{where}: unknown led key(s) {sorted(bad)}. Valid: color, brightness, pattern, rate, fade")
    led = Led(base.color, base.brightness, base.pattern, base.rate, DEFAULT_FADE_S)
    if "color" in spec:
        c = spec["color"]
        if isinstance(c, str):
            if c not in COLORS:
                raise ScriptError(f"{where}: unknown colour '{c}'. Use one of {sorted(COLORS)} or [r, g, b] in 0..1")
            led.color = COLORS[c]
        elif isinstance(c, (list, tuple)) and len(c) == 3 and all(isinstance(x, (int, float)) for x in c):
            led.color = tuple(float(np.clip(x, 0, 1)) for x in c)
        else:
            raise ScriptError(f"{where}: colour must be a name or [r, g, b]")
    if "brightness" in spec:
        led.brightness = float(np.clip(_num(spec["brightness"], where, "brightness"), 0.0, 1.0))
    if "pattern" in spec:
        if spec["pattern"] not in PATTERNS:
            raise ScriptError(f"{where}: unknown pattern '{spec['pattern']}'. Use one of {list(PATTERNS)}")
        led.pattern = spec["pattern"]
        if led.pattern != "steady" and "rate" not in spec:
            led.rate = 1.0
    if "rate" in spec:
        led.rate = max(0.0, _num(spec["rate"], where, "rate"))
    if "fade" in spec:
        led.fade = max(0.0, _num(spec["fade"], where, "fade"))
    if led.pattern == "steady":
        led.rate = 0.0
    return led


def _num(v, where, what):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ScriptError(f"{where}: {what} must be a number, got {v!r}")
    return float(v)


# --- trajectory ----------------------------------------------------------------------------------
class Trajectory:
    """A compiled script: what each servo is told to do, and what the LED shows, at any time t."""

    def __init__(self, name, description=""):
        self.name = name
        self.description = description
        self.duration = 0.0
        self.warnings = []
        self.led_events = []          # [(t, Led)]
        self.labels = []              # [(t, text)] for captions
        self._seg = []                # [(t0, t1, q0, q1, ease)]
        self._ends = None

    def _finalize(self):
        self._ends = np.array([s[1] for s in self._seg])

    def q(self, t):
        """Commanded joint angles in degrees at time t (holds the last pose after the end)."""
        if not self._seg:
            return np.zeros(5)
        i = int(np.searchsorted(self._ends, t, side="right"))
        if i >= len(self._seg):
            return self._seg[-1][3].copy()
        t0, t1, q0, q1, ease = self._seg[i]
        u = 0.0 if t1 <= t0 else (t - t0) / (t1 - t0)
        return q0 + (q1 - q0) * EASES[ease](min(max(u, 0.0), 1.0))

    def led(self, t):
        """(rgb, brightness) of the LED at time t, including fades and patterns."""
        if not self.led_events:
            return np.array(COLORS["warm"]), 1.0
        times = [e[0] for e in self.led_events]
        i = max(0, int(np.searchsorted(times, t, side="right")) - 1)
        t_ev, ev = self.led_events[i]
        color, bright = np.array(ev.color, dtype=float), ev.brightness
        if i > 0 and ev.fade > 0 and t - t_ev < ev.fade:
            prev = self.led_events[i - 1][1]
            a = (t - t_ev) / ev.fade
            color = (1 - a) * np.array(prev.color, dtype=float) + a * color
            bright = (1 - a) * prev.brightness + a * bright
        return color, float(bright * _pattern_level(ev.pattern, ev.rate, t - t_ev))

    def label(self, t):
        text = self.labels[0][1] if self.labels else self.name
        for lt, lx in self.labels:
            if lt <= t:
                text = lx
        return text

    def peak_deg(self):
        """Largest absolute commanded angle per joint over the whole motion."""
        pts = [s[2] for s in self._seg] + [s[3] for s in self._seg]
        return np.max(np.abs(np.array(pts)), axis=0) if pts else np.zeros(5)


# --- compiler ------------------------------------------------------------------------------------
class _Builder:
    def __init__(self, traj):
        self.traj = traj
        self.t = 0.0
        self.q = np.zeros(5)
        self.led = Led()
        self.lo, self.hi = joint_limits_deg()
        self._warned = set()

    def _clamp(self, q, where):
        out = np.clip(q, self.lo, self.hi)
        for i in np.nonzero(out != q)[0]:
            key = (JOINTS[i], round(float(q[i])))
            if key not in self._warned:
                self._warned.add(key)
                self.traj.warnings.append(
                    f"{where}: {JOINTS[i]} {q[i]:.0f} deg is outside the servo range "
                    f"[{self.lo[i]:.0f}, {self.hi[i]:.0f}] and was limited to {out[i]:.0f}")
        return out

    def _move(self, q_new, seconds, ease):
        seconds = max(seconds, MIN_MOVE_S)
        self.traj._seg.append((self.t, self.t + seconds, self.q.copy(), q_new.copy(), ease))
        self.t += seconds
        self.q = q_new.copy()

    def _set_led(self, spec, where, reset=False):
        """Apply an LED spec at the current time. reset=True starts from the default warm steady light,
        so one emotion's pattern (say, flicker) never leaks into the next emotion."""
        self.led = _parse_led(spec, Led() if reset else self.led, where)
        self.traj.led_events.append((self.t, self.led))

    def add_script(self, script, where, intensity, speed, depth):
        if depth > 6:
            raise ScriptError(f"{where}: emotions include each other more than 6 levels deep (a loop?)")
        if not isinstance(script, dict):
            raise ScriptError(f"{where}: a script must be a JSON object with a 'steps' list")
        bad = set(script) - HEADER_KEYS
        if bad:
            raise ScriptError(f"{where}: unknown top-level key(s) {sorted(bad)}. Valid: {sorted(HEADER_KEYS)}")
        self._set_led(script.get("led", {}), f"{where} led", reset=True)
        steps = script.get("steps")
        if not isinstance(steps, list) or not steps:
            raise ScriptError(f"{where}: needs a non-empty 'steps' list")
        self.add_steps(steps, where, intensity, speed, depth)

    def add_steps(self, steps, where, intensity, speed, depth):
        for n, step in enumerate(steps, 1):
            w = f"{where} step {n}"
            if not isinstance(step, dict):
                raise ScriptError(f"{w}: each step must be an object like {{\"pose\": {{...}}, \"time\": 1}}")
            bad = set(step) - STEP_KEYS
            if bad:
                raise ScriptError(f"{w}: unknown key(s) {sorted(bad)}. Valid keys: {sorted(STEP_KEYS)}")
            actions = [a for a in ACTIONS if a in step]
            if len(actions) > 1:
                raise ScriptError(f"{w}: use one action per step, found {actions}")
            if "led" in step:
                self._set_led(step["led"], f"{w} led")
            if not actions:
                if "led" not in step:
                    raise ScriptError(f"{w}: needs one of {list(ACTIONS)} (or just an 'led')")
                continue                                    # LED-only step: takes no time
            act = actions[0]
            ease = step.get("ease", "smooth")
            if ease not in EASES:
                raise ScriptError(f"{w}: unknown ease '{ease}'. Use one of {list(EASES)}")
            seconds = _num(step.get("time", 1.0), w, "time") / speed

            if act == "pose" or act == "delta":
                vals = self._pose_values(step[act], w)
                q_new = self.q.copy()
                for i, v in vals.items():
                    q_new[i] = intensity * v if act == "pose" else q_new[i] + intensity * v
                self._move(self._clamp(q_new, w), seconds, ease)
            elif act == "home":
                self._move(np.zeros(5), seconds, ease)
            elif act == "wait":
                self._move(self.q.copy(), _num(step["wait"], w, "wait") / speed, "linear")
            elif act == "repeat":
                count = step["repeat"]
                if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 200:
                    raise ScriptError(f"{w}: 'repeat' must be a whole number from 1 to 200")
                inner = step.get("steps")
                if not isinstance(inner, list) or not inner:
                    raise ScriptError(f"{w}: 'repeat' needs a 'steps' list")
                for _ in range(count):
                    self.add_steps(inner, f"{w} repeat", intensity, speed, depth)
            elif act == "emotion":
                sub_name = step["emotion"]
                sub = load_script(sub_name)
                self.traj.labels.append((self.t, str(sub.get("name", sub_name))))
                k = _num(step.get("intensity", 1.0), w, "intensity")
                s = _num(step.get("speed", 1.0), w, "speed")
                self.add_script(sub, f"emotion '{sub_name}'", intensity * k, speed * s, depth + 1)

    def _pose_values(self, pose, where):
        if isinstance(pose, (list, tuple)):
            if len(pose) != 5:
                raise ScriptError(f"{where}: a pose list needs 5 numbers in the order {JOINTS}")
            pose = dict(zip(JOINTS, pose))
        if not isinstance(pose, dict) or not pose:
            raise ScriptError(f"{where}: pose must be like {{\"shoulder\": 20, \"wrist\": -10}}")
        bad = [k for k in pose if k not in JOINTS]
        if bad:
            raise ScriptError(f"{where}: unknown joint(s) {bad}. Joints are {JOINTS}")
        return {JOINTS.index(k): _num(v, where, k) for k, v in pose.items()}


def compile_script(script, name=None, intensity=1.0, speed=1.0, return_home=True):
    """Turn a script (dict) into a Trajectory.

    intensity  scales every joint angle (0.5 = half as big, 1.5 = bigger; clamped to the servo limits)
    speed      2.0 plays twice as fast, 0.5 half as fast
    return_home  append a move back to the rest pose if the script ends somewhere else (so loops are smooth)
    """
    if speed <= 0:
        raise ScriptError("speed must be above 0")
    name = name or (script.get("name") if isinstance(script, dict) else None) or "motion"
    traj = Trajectory(name, script.get("description", "") if isinstance(script, dict) else "")
    traj.labels.append((0.0, name))
    b = _Builder(traj)
    b.add_script(script, f"'{name}'", float(intensity), float(speed), 0)
    if return_home and np.max(np.abs(b.q)) > 1.0:
        b._move(np.zeros(5), max(0.8, float(np.max(np.abs(b.q))) / 50.0), "smooth")
    traj.duration = b.t
    traj._finalize()
    return traj


# --- loading -------------------------------------------------------------------------------------
def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        raise ScriptError(f"{path}: not valid JSON (line {e.lineno}, column {e.colno}): {e.msg}. "
                          f"Check for a missing comma or an extra comma before a closing bracket.") from None


def script_names():
    """Names of built-in scripts: {name: path}. Scripts in motions/ are listed too, emotions win name clashes."""
    found = {}
    for folder in (MOTION_DIR, EMOTION_DIR):
        if os.path.isdir(folder):
            for fn in sorted(os.listdir(folder)):
                if fn.endswith(".json") and not fn.startswith("_"):
                    found[fn[:-5]] = os.path.join(folder, fn)
    return found


def load_script(name_or_path):
    """Load a script by built-in name ('happy'), by file path ('motions/my_move.json'), or 'demo'."""
    if name_or_path == "demo":
        return demo_script()
    if os.path.isfile(name_or_path):
        return _read_json(name_or_path)
    names = script_names()
    key = str(name_or_path)[:-5] if str(name_or_path).endswith(".json") else str(name_or_path)
    if key in names:
        return _read_json(names[key])
    raise ScriptError(f"no emotion or script called '{name_or_path}'. Built-in names: {sorted(names)} "
                      f"(or give a path to a .json file, or 'demo')")


DEMO_ORDER = ["greeting", "neutral", "happy", "excited", "curious", "listening", "thinking", "confused",
              "surprised", "angry", "shy", "sad", "sleepy", "nod_yes", "shake_no"]


def demo_script():
    names = [n for n in DEMO_ORDER if n in script_names()]
    steps = []
    for n in names:
        steps += [{"emotion": n}, {"wait": 0.4}]
    return {"name": "demo", "description": "Every emotion and gesture in a row", "led": {"color": "warm"}, "steps": steps}


def list_scripts():
    """Info on every built-in script: name, kind, description, peak joint angles, duration."""
    rows = []
    for name, path in script_names().items():
        data = _read_json(path)
        tr = compile_script(data, name=name)
        rows.append({"name": name, "kind": data.get("kind", "motion"), "description": data.get("description", ""),
                     "duration": tr.duration, "peak_deg": tr.peak_deg(), "warnings": tr.warnings,
                     "folder": os.path.basename(os.path.dirname(path))})
    return rows


def poses_to_script(poses, seconds_per_pose=1.5, hold=0.3, name="my_move"):
    """Turn the poses.json written by record_angles.py (SPACE key) into a motion script dict."""
    if not isinstance(poses, list) or not poses:
        raise ScriptError("poses file is empty. Run record_angles.py and press SPACE to save poses first.")
    steps = []
    for p in poses:
        deg = p.get("deg") if isinstance(p, dict) else None
        if not isinstance(deg, dict):
            raise ScriptError("each pose needs a 'deg' object (this is what record_angles.py writes)")
        steps.append({"pose": {j: float(deg[j]) for j in JOINTS if j in deg},
                      "time": seconds_per_pose, "note": p.get("name", "")})
        if hold > 0:
            steps.append({"wait": hold})
    return {"name": name, "description": "Built from poses captured with record_angles.py",
            "kind": "motion", "led": {"color": "warm"}, "steps": steps}
