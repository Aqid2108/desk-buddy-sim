"""Quick self-test:  python -m unittest discover tests -v"""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import desk_buddy  # noqa: E402,F401
from desk_buddy import Lamp, ScriptError, compile_script, load_script, record  # noqa: E402
from desk_buddy.script import list_scripts, poses_to_script  # noqa: E402
from desk_buddy.player import run_headless  # noqa: E402


class Scripts(unittest.TestCase):
    def test_every_builtin_compiles_within_servo_limits(self):
        rows = list_scripts()
        self.assertGreaterEqual(len(rows), 15)
        for r in rows:
            self.assertEqual(r["warnings"], [], r["name"])
            self.assertGreater(r["duration"], 1.0, r["name"])

    def test_motion_examples_compile(self):
        for fn in os.listdir(os.path.join(ROOT, "motions")):
            if fn.endswith(".json"):
                tr = compile_script(load_script(os.path.join(ROOT, "motions", fn)))
                self.assertEqual(tr.warnings, [], fn)

    def test_intensity_and_speed(self):
        script = {"steps": [{"pose": {"shoulder": 40}, "time": 2.0}]}
        base = compile_script(script, return_home=False)
        self.assertAlmostEqual(base.q(2.0)[1], 40.0, places=3)
        self.assertAlmostEqual(compile_script(script, intensity=0.5, return_home=False).q(2.0)[1], 20.0, places=3)
        self.assertAlmostEqual(compile_script(script, speed=2.0, return_home=False).duration, 1.0, places=3)

    def test_out_of_range_is_limited_with_warning(self):
        tr = compile_script({"steps": [{"pose": {"shoulder": 120}, "time": 1}]}, return_home=False)
        self.assertTrue(tr.warnings)
        self.assertLessEqual(tr.q(1.0)[1], 70.0)

    def test_helpful_errors(self):
        with self.assertRaisesRegex(ScriptError, "unknown joint"):
            compile_script({"steps": [{"pose": {"neck": 10}}]})
        with self.assertRaisesRegex(ScriptError, "unknown colour"):
            compile_script({"steps": [{"led": {"color": "magenta"}}]})
        with self.assertRaisesRegex(ScriptError, "no emotion or script called"):
            load_script("not_an_emotion")

    def test_poses_to_script(self):
        with open(os.path.join(ROOT, "examples", "poses_example.json"), encoding="utf-8") as fh:
            poses = json.load(fh)
        tr = compile_script(poses_to_script(poses, seconds_per_pose=1.0))
        self.assertGreater(tr.duration, 3.0)


class Simulation(unittest.TestCase):
    def test_model_matches_notes(self):
        lamp = Lamp()
        self.assertEqual(lamp.m.nu, 5)
        self.assertAlmostEqual(float(lamp.m.body_subtreemass[0]), 2.339, places=2)

    def test_builtin_emotions_run_clean(self):
        for r in list_scripts():
            res = run_headless(compile_script(load_script(r["name"]), name=r["name"]))
            self.assertTrue(res["finite"], r["name"])
            self.assertEqual(res["contacts_max"] - res["contacts_rest"], 0, r["name"] + " touches itself")

    def test_record_writes_csv_and_sheet(self):
        with tempfile.TemporaryDirectory() as d:
            tr = compile_script(load_script("nod_yes"), name="nod_yes")
            out = record(tr, csv_path=os.path.join(d, "x.csv"), sheet=os.path.join(d, "x.png"), size=(240, 180))
            self.assertTrue(os.path.getsize(out["csv"]) > 1000 and os.path.getsize(out["sheet"]) > 1000)
            with open(out["csv"], encoding="utf-8") as fh:
                header = fh.readline().strip().split(",")
            self.assertEqual(header[:6], ["time_s", "base_yaw_rad", "shoulder_rad", "elbow_rad", "wrist_rad", "head_yaw_rad"])


if __name__ == "__main__":
    unittest.main()
