"""Desk Buddy lamp simulator: emotions, programmable movements and recordings.

Import order matters: the OpenGL backend has to be chosen before `mujoco` is imported.
"""
import os
import sys

# Headless Linux (SSH, containers, CI) has no window system, so use EGL for offscreen rendering.
# Windows, macOS and desktop Linux keep MuJoCo's normal backend. An explicit MUJOCO_GL always wins.
if sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    os.environ.setdefault("MUJOCO_GL", "egl")

from .lamp import JOINTS, Lamp  # noqa: E402
from .script import ScriptError, Trajectory, compile_script, list_scripts, load_script  # noqa: E402
from .player import play_live, record  # noqa: E402

__all__ = ["JOINTS", "Lamp", "ScriptError", "Trajectory", "compile_script", "list_scripts",
           "load_script", "play_live", "record"]
