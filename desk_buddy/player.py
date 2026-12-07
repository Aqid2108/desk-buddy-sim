"""Run a compiled Trajectory: live in the MuJoCo viewer, or headless into mp4 / gif / csv / png files."""
import csv
import os
import time

import numpy as np

from .lamp import JOINTS, Lamp

LOG_HZ = 50          # CSV sample rate, the same as record_angles.py
SETTLE_S = 0.6       # keep recording a moment after the script ends so the last move can settle


def _caption_font(size):
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size=size)       # Pillow 10.1+
    except TypeError:
        return ImageFont.load_default()


def _with_caption(frame, text, t):
    from PIL import Image, ImageDraw
    img = Image.fromarray(frame)
    draw = ImageDraw.Draw(img)
    h = img.height
    draw.text((16, 12), text, fill=(255, 255, 255), font=_caption_font(max(18, h // 16)),
              stroke_width=2, stroke_fill=(0, 0, 0))
    draw.text((16, 12 + max(18, h // 16) + 8), f"{t:4.1f} s", fill=(210, 210, 210),
              font=_caption_font(max(12, h // 32)), stroke_width=1, stroke_fill=(0, 0, 0))
    return np.asarray(img)


def play_live(traj, loop=False, pause_between=1.0):
    """Open the MuJoCo viewer and play the motion in real time. Close the window to stop."""
    import mujoco
    import mujoco.viewer

    lamp = Lamp()
    m, d = lamp.m, lamp.d
    total = traj.duration + SETTLE_S + (pause_between if loop else 0.0)
    with mujoco.viewer.launch_passive(m, d) as v:
        v.cam.lookat[:] = (0.06, 0.0, 0.25)             # frame the lamp's face from the front-right
        v.cam.distance, v.cam.azimuth, v.cam.elevation = 0.95, 150.0, -12.0
        wall0 = time.perf_counter()
        last_label = None
        while v.is_running():
            wall = time.perf_counter() - wall0
            if loop and wall >= total:                  # restart from the rest pose
                lamp.reset()
                wall0 = time.perf_counter()
                wall = 0.0
            while d.time < min(wall, total) and v.is_running():
                t = d.time
                rgb, b = traj.led(t)
                lamp.set_led(rgb, b)
                lamp.step(traj.q(t))
            label = traj.label(d.time)
            if label != last_label:
                print(f"  t={d.time:5.1f}s  {label}")
                last_label = label
            v.sync()
            time.sleep(0.004)


def signature_time(traj):
    """A representative moment of the motion: far from the rest pose and with the LED on. Used for stills."""
    ts = np.arange(0.0, max(traj.duration, 0.1), 0.05)
    dev = np.array([np.abs(traj.q(t)).sum() for t in ts])
    led = np.array([traj.led(t)[1] for t in ts])
    score = dev / max(dev.max(), 1e-6) + 0.35 * led
    return float(ts[int(np.argmax(score))])


def record(traj, mp4=None, gif=None, csv_path=None, sheet=None, still=None, camera="face", size=(960, 720),
           fps=30, caption=True, gif_width=480, gif_fps=15, gif_colors=64, sheet_frames=8):
    """Run the motion headless (no window) and save recordings. Returns a dict of what was written.

    mp4        video of the lamp (H.264)
    gif        small looping animation (large files, best for short clips)
    csv_path   joint angles over time (actual and commanded) plus LED colour, 50 samples per second
    sheet      one PNG with several frames side by side, for a quick look without playing a video
    still      one PNG of the motion's signature pose
    """
    lamp = Lamp()
    video = bool(mp4 or gif)
    total = traj.duration + SETTLE_S
    n_steps = int(round(total / lamp.timestep))
    render_every = max(1, int(round(1.0 / (fps * lamp.timestep))))
    log_every = max(1, int(round(1.0 / (LOG_HZ * lamp.timestep))))
    sheet_steps = set(int(x) for x in np.linspace(0, n_steps - 1, sheet_frames)) if sheet else set()
    still_step = min(n_steps - 1, int((signature_time(traj) + 0.12) / lamp.timestep)) if still else -1
    rows, gif_frames, sheet_imgs, sheet_times, still_frame = [], [], [], [], None
    writer = None
    written = {}
    try:
        if mp4:
            import imageio.v2 as imageio
            os.makedirs(os.path.dirname(os.path.abspath(mp4)), exist_ok=True)
            writer = imageio.get_writer(mp4, fps=fps, codec="libx264", quality=8, macro_block_size=1,
                                        pixelformat="yuv420p")
        for i in range(n_steps):
            t = lamp.time
            target = traj.q(t)
            rgb, b = traj.led(t)
            lamp.set_led(rgb, b)
            lamp.step(target)
            if i % log_every == 0:
                q = lamp.joints_deg()
                rows.append([round(lamp.time, 3), *np.round(np.radians(q), 4), *np.round(q, 2),
                             *np.round(target, 2), *np.round(rgb * b, 3)])
            is_video_frame = video and i % render_every == 0
            if is_video_frame or i in sheet_steps or i == still_step:
                frame = lamp.render(camera, size[0], size[1])
                if caption:
                    frame = _with_caption(frame, traj.label(t), t)
                if is_video_frame:
                    if writer:
                        writer.append_data(frame)
                    if gif:
                        gif_frames.append(frame)
                if i in sheet_steps:
                    sheet_imgs.append(frame)
                    sheet_times.append(t)
                if i == still_step:
                    still_frame = frame
    finally:
        if writer:
            writer.close()
            written["mp4"] = mp4
        lamp.close()

    if csv_path:
        os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["time_s"] + [j + "_rad" for j in JOINTS] + [j + "_deg" for j in JOINTS]
                       + [j + "_target_deg" for j in JOINTS] + ["led_r", "led_g", "led_b"])
            w.writerows(rows)
        written["csv"] = csv_path
    if gif and gif_frames:
        from PIL import Image
        os.makedirs(os.path.dirname(os.path.abspath(gif)), exist_ok=True)
        step = max(1, int(round(fps / gif_fps)))
        imgs = []
        for fr in gif_frames[::step]:
            im = Image.fromarray(fr)
            im = im.resize((gif_width, int(im.height * gif_width / im.width)), Image.LANCZOS)
            imgs.append(im.convert("P", palette=Image.ADAPTIVE, colors=gif_colors))
        imgs[0].save(gif, save_all=True, append_images=imgs[1:], duration=int(1000 / gif_fps),
                     loop=0, optimize=True, disposal=1)
        written["gif"] = gif
    if sheet and sheet_imgs:
        from PIL import Image, ImageDraw
        os.makedirs(os.path.dirname(os.path.abspath(sheet)), exist_ok=True)
        cols = 4
        rows_n = int(np.ceil(len(sheet_imgs) / cols))
        tw = 480
        th = int(sheet_imgs[0].shape[0] * tw / sheet_imgs[0].shape[1])
        canvas = Image.new("RGB", (cols * tw, rows_n * th))
        for k, fr in enumerate(sheet_imgs):
            im = Image.fromarray(fr).resize((tw, th), Image.LANCZOS)
            ImageDraw.Draw(im).text((8, th - 22), f"{sheet_times[k]:.1f}s", fill=(255, 255, 255),
                                    stroke_width=2, stroke_fill=(0, 0, 0))
            canvas.paste(im, ((k % cols) * tw, (k // cols) * th))
        canvas.save(sheet)
        written["sheet"] = sheet
    if still and still_frame is not None:
        from PIL import Image
        os.makedirs(os.path.dirname(os.path.abspath(still)), exist_ok=True)
        Image.fromarray(still_frame).save(still)
        written["still"] = still
    return written


def run_headless(traj):
    """Run the physics only (no rendering) and report how well the servos tracked the commands.

    Returns {"max_err_deg": per-joint worst tracking error, "contacts_max": most simultaneous contacts,
             "finite": True if the state never blew up}.
    """
    lamp = Lamp()
    n_steps = int(round((traj.duration + SETTLE_S) / lamp.timestep))
    worst = np.zeros(5)
    contacts = 0
    base_contacts = None
    finite = True
    for i in range(n_steps):
        t = lamp.time
        target = traj.q(t)
        lamp.step(target)
        if i % 10 == 0:
            worst = np.maximum(worst, np.abs(lamp.joints_deg() - lamp.clamp_deg(target)))
            if base_contacts is None:
                base_contacts = lamp.contacts()
            contacts = max(contacts, lamp.contacts())
            if not np.all(np.isfinite(lamp.d.qpos)):
                finite = False
                break
    return {"max_err_deg": worst, "contacts_max": contacts, "contacts_rest": base_contacts or 0, "finite": finite}
