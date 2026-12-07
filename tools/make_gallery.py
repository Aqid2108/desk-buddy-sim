"""Regenerate the gallery: docs/videos/<name>.mp4, docs/stills/<name>.png, docs/emotions_montage.jpg, docs/videos/demo.mp4.

    python tools/make_gallery.py            (takes several minutes: every emotion is rendered frame by frame)
    python tools/make_gallery.py happy sad  (only these)
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import desk_buddy  # noqa: E402,F401  (chooses the OpenGL backend before mujoco loads)
from desk_buddy import compile_script, load_script, record  # noqa: E402
from desk_buddy.script import DEMO_ORDER, script_names  # noqa: E402

VIDEOS = os.path.join(ROOT, "docs", "videos")
STILLS = os.path.join(ROOT, "docs", "stills")
SIZE, FPS = (480, 360), 15


def main(names):
    os.makedirs(VIDEOS, exist_ok=True)
    os.makedirs(STILLS, exist_ok=True)
    for n in names:
        tr = compile_script(load_script(n), name=n)
        print(f"recording {n} ({tr.duration:.1f}s) ...", flush=True)
        record(tr, mp4=os.path.join(VIDEOS, n + ".mp4"), still=os.path.join(STILLS, n + ".png"),
               size=SIZE, fps=FPS)
    montage()
    demo()


def montage():
    from PIL import Image
    order = [n for n in DEMO_ORDER if os.path.exists(os.path.join(STILLS, n + ".png"))]
    if not order:
        return
    cols, tw, th = 5, 384, 288
    rows = -(-len(order) // cols)
    canvas = Image.new("RGB", (cols * tw, rows * th), (30, 34, 40))
    for k, n in enumerate(order):
        im = Image.open(os.path.join(STILLS, n + ".png")).convert("RGB").resize((tw, th), Image.LANCZOS)
        canvas.paste(im, ((k % cols) * tw, (k // cols) * th))
    canvas.save(os.path.join(ROOT, "docs", "emotions_montage.jpg"), quality=86)
    print("wrote docs/emotions_montage.jpg")


def demo():
    import imageio_ffmpeg
    parts = [n for n in DEMO_ORDER if os.path.exists(os.path.join(VIDEOS, n + ".mp4"))]
    if len(parts) < 2:
        return
    lst = os.path.join(VIDEOS, "_concat.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for n in parts:
            f.write(f"file '{n}.mp4'\n")
    out = os.path.join(VIDEOS, "demo.mp4")
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", lst, "-c", "copy", out], check=True)
    os.remove(lst)
    print("wrote docs/videos/demo.mp4")


if __name__ == "__main__":
    all_names = [n for n in script_names() if os.path.dirname(script_names()[n]).endswith("emotions")]
    main(sys.argv[1:] or all_names)
