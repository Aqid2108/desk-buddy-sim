"""Desk Buddy lamp - MuJoCo demo.
  python run_demo.py             headless: sweeps all 5 joints, prints tracking error, writes lamp_frame.png
  python run_demo.py --viewer    interactive window (needs a display; use `mjpython` on macOS)
  python run_demo.py --video     writes lamp_demo.mp4 (needs imageio + imageio-ffmpeg)
Joint order: base_yaw, shoulder, elbow, wrist, head_yaw  (ctrl = target angle in rad)
"""
import sys, os

# The OpenGL backend must be chosen BEFORE mujoco is imported. EGL is for headless Linux only;
# Windows, macOS and desktop Linux keep MuJoCo's default (an explicit MUJOCO_GL always wins).
if sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    os.environ.setdefault("MUJOCO_GL", "egl")

import numpy as np, mujoco

here = os.path.dirname(os.path.abspath(__file__))
m = mujoco.MjModel.from_xml_path(os.path.join(here, "lamp.xml"))
d = mujoco.MjData(m)
AMP  = np.array([1.0, 0.6, 0.9, 0.7, 1.2])
FREQ = np.array([0.30, 0.25, 0.30, 0.35, 0.40])
def target(t): return AMP * np.sin(2 * np.pi * FREQ * t)

if "--viewer" in sys.argv:
    import mujoco.viewer
    with mujoco.viewer.launch_passive(m, d) as v:
        while v.is_running():
            d.ctrl[:] = target(d.time)
            mujoco.mj_step(m, d); v.sync()
    sys.exit()

def render(path, cam="iso", qpos=None):
    pass  # backend already chosen at the top of the file
    r = mujoco.Renderer(m, 720, 960); dd = mujoco.MjData(m)
    if qpos is not None: dd.qpos[:] = qpos
    mujoco.mj_forward(m, dd); r.update_scene(dd, camera=cam)
    img = r.render(); r.close()
    import PIL.Image as I; I.fromarray(img).save(path); return img

if "--video" in sys.argv:
    import imageio.v2 as imageio
    pass  # backend already chosen at the top of the file
    r = mujoco.Renderer(m, 720, 960); frames = []
    while d.time < 10:
        d.ctrl[:] = target(d.time); mujoco.mj_step(m, d)
        if len(frames) < d.time * 30:
            r.update_scene(d, camera="iso"); frames.append(r.render())
    imageio.mimsave(os.path.join(here, "lamp_demo.mp4"), frames, fps=30); sys.exit()

err = []
for _ in range(int(8 / m.opt.timestep)):
    d.ctrl[:] = target(d.time); mujoco.mj_step(m, d); err.append(d.ctrl - d.qpos)
err = np.array(err)
print("tracking RMS error [rad]:", dict(zip(["yaw", "shoulder", "elbow", "wrist", "head"], np.round(np.sqrt((err**2).mean(0)), 3))))
print("light tip position [m]:", np.round(d.site("lamp_tip").xpos, 3))
try:
    render(os.path.join(here, "lamp_frame.png")); print("wrote lamp_frame.png")
except Exception as e:
    print("render skipped:", e)
