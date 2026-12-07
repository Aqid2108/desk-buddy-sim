"""Record and save joint angles from the Desk Buddy lamp MuJoCo model.

  python record_angles.py            open the viewer, move the lamp with the Control sliders
                                      SPACE  = save the current pose to poses.json
                                      closing the window = save the whole motion to recording.csv
  python record_angles.py --play recording.csv    replay a saved motion
  python record_angles.py --play poses.json       step through the saved poses (2 s each)

Angles are the five joints: base_yaw, shoulder, elbow, wrist, head_yaw (rad and deg).
"""
import sys, os, json, csv, time
import numpy as np
import mujoco, mujoco.viewer

here = os.path.dirname(os.path.abspath(__file__))
m = mujoco.MjModel.from_xml_path(os.path.join(here, "lamp.xml"))
d = mujoco.MjData(m)
JOINTS = ["base_yaw", "shoulder", "elbow", "wrist", "head_yaw"]

def play(path):
    if path.endswith(".json"):
        poses = json.load(open(path))
        steps = [(2.0, np.array([p["rad"][j] for j in JOINTS])) for p in poses]
    else:
        rows = list(csv.DictReader(open(path)))
        t = np.array([float(r["time_s"]) for r in rows])
        q = np.array([[float(r[j + "_rad"]) for j in JOINTS] for r in rows])
        steps = [(t[i] - t[i - 1] if i else 0.0, q[i]) for i in range(len(rows))]
    with mujoco.viewer.launch_passive(m, d) as v:
        for dt, q in steps:
            if not v.is_running(): break
            d.ctrl[:] = q
            end = d.time + (dt if dt > 0 else 0.0)
            while d.time < end and v.is_running():
                mujoco.mj_step(m, d); v.sync(); time.sleep(m.opt.timestep)
        while v.is_running():       # hold last pose until the window is closed
            mujoco.mj_step(m, d); v.sync(); time.sleep(m.opt.timestep)

def record():
    poses, log = [], []
    def on_key(keycode):
        if keycode == 32:           # SPACE
            q = d.qpos[:5].copy()
            poses.append({"name": f"pose_{len(poses) + 1}",
                          "rad": {j: round(float(q[i]), 4) for i, j in enumerate(JOINTS)},
                          "deg": {j: round(float(np.degrees(q[i])), 1) for i, j in enumerate(JOINTS)}})
            json.dump(poses, open(os.path.join(here, "poses.json"), "w"), indent=2)
            print(f"saved pose_{len(poses)}: " + ", ".join(f"{j}={np.degrees(q[i]):.1f} deg" for i, j in enumerate(JOINTS)))
    with mujoco.viewer.launch_passive(m, d, key_callback=on_key) as v:
        print("Drag the Control sliders (right panel). SPACE saves a pose. Close the window to save recording.csv")
        last = 0.0
        while v.is_running():
            mujoco.mj_step(m, d); v.sync(); time.sleep(m.opt.timestep)
            if d.time - last >= 0.02:               # log at 50 Hz
                last = d.time
                log.append([d.time, *d.qpos[:5]])
    with open(os.path.join(here, "recording.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_s"] + [j + "_rad" for j in JOINTS] + [j + "_deg" for j in JOINTS])
        for r in log:
            w.writerow([round(r[0], 3)] + [round(x, 4) for x in r[1:]] + [round(float(np.degrees(x)), 2) for x in r[1:]])
    print(f"saved recording.csv ({len(log)} samples) and {len(poses)} pose(s) in poses.json")

if "--play" in sys.argv:
    play(sys.argv[sys.argv.index("--play") + 1])
else:
    record()
