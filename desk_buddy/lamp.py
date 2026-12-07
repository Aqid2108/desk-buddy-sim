"""Thin wrapper around the MuJoCo lamp model: joint limits, LED colour, stepping and rendering."""
import os

import numpy as np
import mujoco

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_PATH = os.path.join(ROOT, "lamp.xml")
JOINTS = ["base_yaw", "shoulder", "elbow", "wrist", "head_yaw"]   # same order as lamp.xml / record_angles.py

# Named LED colours (r, g, b in 0..1). Any script can also give its own [r, g, b].
COLORS = {
    "warm":   (1.00, 0.82, 0.45),
    "white":  (1.00, 1.00, 1.00),
    "yellow": (1.00, 0.90, 0.20),
    "orange": (1.00, 0.50, 0.08),
    "red":    (1.00, 0.08, 0.08),
    "pink":   (1.00, 0.40, 0.70),
    "purple": (0.60, 0.25, 1.00),
    "blue":   (0.20, 0.40, 1.00),
    "cyan":   (0.10, 0.90, 1.00),
    "green":  (0.20, 1.00, 0.35),
    "off":    (0.00, 0.00, 0.00),
}


_LIMITS = None


def joint_limits_deg():
    """(low, high) joint limits in degrees, read once from lamp.xml (the servo control ranges)."""
    global _LIMITS
    if _LIMITS is None:
        m = mujoco.MjModel.from_xml_path(MODEL_PATH)
        rng = np.degrees(m.actuator_ctrlrange)
        _LIMITS = (rng[:, 0].copy(), rng[:, 1].copy())
    return _LIMITS


class Lamp:
    """One simulated lamp. Angles are in degrees at this API; MuJoCo itself uses radians."""

    def __init__(self):
        self.m = mujoco.MjModel.from_xml_path(MODEL_PATH)
        self.d = mujoco.MjData(self.m)
        rng = np.degrees(self.m.actuator_ctrlrange)
        self.lo, self.hi = rng[:, 0], rng[:, 1]                 # per-joint limits in degrees
        self._light = self.m.light("lamp_led").id
        self._mat = self.m.material("led_mat").id
        self._renderer = None
        self._renderer_size = None
        self.reset()

    # --- state -----------------------------------------------------------------------------
    def reset(self):
        mujoco.mj_resetData(self.m, self.d)
        mujoco.mj_forward(self.m, self.d)
        self.set_led((1.0, 0.82, 0.45), 1.0)

    def clamp_deg(self, q_deg):
        return np.clip(q_deg, self.lo, self.hi)

    def joints_deg(self):
        return np.degrees(self.d.qpos[:5])

    @property
    def time(self):
        return self.d.time

    @property
    def timestep(self):
        return self.m.opt.timestep

    # --- control ---------------------------------------------------------------------------
    def step(self, q_target_deg):
        """Advance one physics step with the servos commanded to q_target_deg."""
        self.d.ctrl[:] = np.radians(q_target_deg)
        mujoco.mj_step(self.m, self.d)

    def set_led(self, rgb, brightness=1.0):
        """Colour and brightness of the head LED (the visible bulb and the light it casts)."""
        rgb = np.clip(np.asarray(rgb, dtype=float), 0.0, 1.0)
        b = float(np.clip(brightness, 0.0, 1.0))
        self.m.light_diffuse[self._light] = rgb * b
        self.m.light_active[self._light] = 1 if b > 0.02 else 0
        glow = rgb * (0.12 + 0.88 * b)                           # a dim LED still looks tinted, not black
        self.m.mat_rgba[self._mat] = [glow[0], glow[1], glow[2], 1.0]
        self.m.mat_emission[self._mat] = b

    def contacts(self):
        """Number of active contacts (the floor and the base are normal; the arm touching itself is not)."""
        return int(self.d.ncon)

    # --- rendering -------------------------------------------------------------------------
    def render(self, camera="face", width=960, height=720):
        if self._renderer is None or self._renderer_size != (width, height):
            self.close()
            self._renderer = mujoco.Renderer(self.m, height, width)   # MuJoCo wants height first
            self._renderer_size = (width, height)
        self._renderer.update_scene(self.d, camera=camera)
        return self._renderer.render().copy()

    def close(self):
        if self._renderer is not None:
            self._renderer.close()
            self._renderer = None
