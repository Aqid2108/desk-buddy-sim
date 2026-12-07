#!/usr/bin/env python3
"""Desk Buddy lamp simulator - command line.

  python buddy.py emotions                       list the built-in emotions and gestures
  python buddy.py play happy                     watch an emotion in the MuJoCo window
  python buddy.py play motions/my_move.json      watch your own motion script
  python buddy.py record happy                   save recordings/happy.mp4 and recordings/happy.csv
  python buddy.py record happy --gif             also save a small looping GIF
  python buddy.py record demo                    every emotion in one video
  python buddy.py from-poses poses.json          turn poses saved with record_angles.py into a motion script
  python buddy.py check                          self-test: every emotion loads, stays in range, and runs

Options that work with play and record:  --speed 1.5 (faster)   --intensity 0.5 (smaller moves)
"""
import argparse
import os
import sys

import desk_buddy  # noqa: F401  (must come before mujoco so the OpenGL backend is chosen first)
from desk_buddy import ScriptError, compile_script, list_scripts, load_script
from desk_buddy.script import poses_to_script

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "recordings")


def _traj(args):
    script = load_script(args.motion)
    name = script.get("name") if isinstance(script, dict) else None
    if args.motion not in ("demo",) and os.path.isfile(args.motion):
        name = name or os.path.splitext(os.path.basename(args.motion))[0]
    traj = compile_script(script, name=name or args.motion, intensity=args.intensity, speed=args.speed,
                          return_home=not args.no_return)
    for w in traj.warnings:
        print("warning:", w)
    return traj


def cmd_emotions(args):
    rows = list_scripts()
    print(f"{'name':<11} {'kind':<8} {'secs':>5}  what it does")
    print("-" * 78)
    for kind in ("emotion", "gesture", "motion"):
        for r in rows:
            if r["kind"] == kind:
                print(f"{r['name']:<11} {r['kind']:<8} {r['duration']:5.1f}  {r['description']}")
    print("\nTry:  python buddy.py play happy      |      python buddy.py record happy --gif")
    print("Files are in the emotions/ folder - copy one, edit it, and play it.")


def cmd_play(args):
    from desk_buddy import play_live
    traj = _traj(args)
    print(f"Playing '{traj.name}' ({traj.duration:.1f} s). Close the window to stop."
          + ("  Looping." if args.loop else ""))
    if sys.platform == "darwin" and "mjpython" not in sys.executable:
        print("note: on macOS the viewer needs 'mjpython buddy.py play ...' instead of 'python'.")
    play_live(traj, loop=args.loop)


def _parse_size(text):
    try:
        w, h = text.lower().split("x")
        return int(w), int(h)
    except ValueError:
        raise SystemExit("--size must look like 960x720")


def cmd_record(args):
    from desk_buddy import record
    traj = _traj(args)
    base = os.path.join(args.out_dir, os.path.basename(traj.name).replace(" ", "_"))
    mp4 = args.mp4 or (None if args.no_video else base + ".mp4")
    csv_path = args.csv or (None if args.no_csv else base + ".csv")
    gif = args.gif if isinstance(args.gif, str) else (base + ".gif" if args.gif else None)
    print(f"Recording '{traj.name}' ({traj.duration:.1f} s) ... this takes a little while.")
    done = record(traj, mp4=mp4, gif=gif, csv_path=csv_path, sheet=args.sheet, still=args.still, camera=args.camera,
                  size=_parse_size(args.size), fps=args.fps, caption=not args.no_caption)
    for kind, path in done.items():
        print(f"  saved {kind:<5} {os.path.relpath(path)}")


def cmd_record_all(args):
    from desk_buddy import record
    out = os.path.join(args.out_dir, "emotions")
    for r in list_scripts():
        if r["folder"] != "emotions":
            continue
        args.motion = r["name"]
        traj = _traj(args)
        base = os.path.join(out, r["name"])
        print(f"Recording '{r['name']}' ({traj.duration:.1f} s)")
        record(traj, mp4=None if args.no_video else base + ".mp4", gif=base + ".gif" if args.gif else None,
               csv_path=None if args.no_csv else base + ".csv", camera=args.camera,
               size=_parse_size(args.size), fps=args.fps, caption=not args.no_caption)
    print("done:", os.path.relpath(out))


def cmd_from_poses(args):
    import json
    try:
        poses = json.load(open(args.poses, encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SystemExit(f"could not read {args.poses}: {e}")
    name = args.name or os.path.splitext(os.path.basename(args.output or "my_move.json"))[0]
    script = poses_to_script(poses, seconds_per_pose=args.time, hold=args.hold, name=name)
    out = args.output or os.path.join(HERE, "motions", name + ".json")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    lines = [json.dumps(s) for s in script["steps"]]
    body = ('{\n  "name": %s,\n  "kind": "motion",\n  "description": %s,\n  "led": {"color": "warm"},\n  "steps": [\n    %s\n  ]\n}\n'
            % (json.dumps(name), json.dumps(script["description"]), ",\n    ".join(lines)))
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(body)
    print(f"wrote {os.path.relpath(out)} with {len(poses)} pose(s). Play it with:  python buddy.py play {os.path.relpath(out)}")


def cmd_check(args):
    import numpy as np
    from desk_buddy.player import run_headless
    ok = True
    print("Checking every built-in emotion and gesture (physics only, no window) ...")
    print(f"{'name':<11} {'secs':>5}  {'worst tracking error (deg)':<28} {'contacts':>8}  result")
    for r in list_scripts():
        traj = compile_script(load_script(r["name"]), name=r["name"])
        res = run_headless(traj)
        extra = res["contacts_max"] - res["contacts_rest"]
        problems = []
        if r["warnings"]:
            problems.append("angle outside servo range")
        if not res["finite"]:
            problems.append("simulation blew up")
        if extra > 0:
            problems.append("lamp touches itself or the floor")
        print(f"{r['name']:<11} {r['duration']:5.1f}  {float(np.max(res['max_err_deg'])):>10.1f} (max over joints)   "
              f"{extra:>8}  {'OK' if not problems else 'PROBLEM: ' + ', '.join(problems)}")
        ok &= not problems
    print("\nAll good." if ok else "\nSome emotions need attention (see above).")
    return 0 if ok else 1


def main(argv=None):
    p = argparse.ArgumentParser(description="Desk Buddy lamp simulator: emotions, movements, recordings.",
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--speed", type=float, default=1.0, help="1.5 = 50%% faster, 0.5 = half speed")
        sp.add_argument("--intensity", type=float, default=1.0, help="scale all joint angles (0.5 = subtle, 1.3 = dramatic)")
        sp.add_argument("--no-return", action="store_true", help="do not add a move back to the rest pose at the end")

    def rec_opts(sp):
        sp.add_argument("--camera", default="face", choices=["face", "front", "iso"], help="camera angle (default face)")
        sp.add_argument("--size", default="960x720", help="video size, e.g. 960x720")
        sp.add_argument("--fps", type=int, default=30)
        sp.add_argument("--no-caption", action="store_true", help="do not write the emotion name on the video")
        sp.add_argument("--no-video", action="store_true")
        sp.add_argument("--no-csv", action="store_true")
        sp.add_argument("--out-dir", default=OUT_DIR, help="where recordings go (default: recordings/)")

    sp = sub.add_parser("emotions", help="list built-in emotions and gestures")
    sp.set_defaults(fn=cmd_emotions)

    sp = sub.add_parser("play", help="watch a motion in the MuJoCo window")
    sp.add_argument("motion", help="emotion name (happy), script path (motions/x.json), or 'demo'")
    sp.add_argument("--loop", action="store_true", help="repeat until you close the window")
    common(sp)
    sp.set_defaults(fn=cmd_play)

    sp = sub.add_parser("record", help="save a motion as mp4 / csv / gif / contact sheet")
    sp.add_argument("motion")
    sp.add_argument("--mp4", help="video path (default recordings/<name>.mp4)")
    sp.add_argument("--csv", help="joint-angle log path (default recordings/<name>.csv)")
    sp.add_argument("--gif", nargs="?", const=True, default=None, metavar="PATH", help="also save a small GIF")
    sp.add_argument("--sheet", metavar="PNG", help="also save a PNG with 8 frames side by side")
    sp.add_argument("--still", metavar="PNG", help="also save one PNG of the motion's most characteristic pose")
    common(sp)
    rec_opts(sp)
    sp.set_defaults(fn=cmd_record)

    sp = sub.add_parser("record-all", help="record every built-in emotion and gesture")
    sp.add_argument("--gif", action="store_true")
    common(sp)
    rec_opts(sp)
    sp.set_defaults(fn=cmd_record_all)

    sp = sub.add_parser("from-poses", help="turn poses.json (from record_angles.py) into a motion script")
    sp.add_argument("poses", help="poses.json written by record_angles.py")
    sp.add_argument("-o", "--output", help="where to write the script (default motions/<name>.json)")
    sp.add_argument("--name", help="name of the motion")
    sp.add_argument("--time", type=float, default=1.5, help="seconds to move between poses (default 1.5)")
    sp.add_argument("--hold", type=float, default=0.3, help="seconds to pause on each pose (default 0.3)")
    sp.set_defaults(fn=cmd_from_poses)

    sp = sub.add_parser("check", help="self-test every built-in emotion")
    sp.set_defaults(fn=cmd_check)

    args = p.parse_args(argv)
    try:
        return args.fn(args) or 0
    except ScriptError as e:
        print(f"\nCould not use that motion script:\n  {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
