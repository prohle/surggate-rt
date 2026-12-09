"""McSharry ECGSYN-driven synthetic aortic-root / Left Coronary Ostium motion + OpenIGTLink v2 framing.

ECGSYN (McSharry et al., 2003, IEEE TBME) is an ECG model: three coupled ODEs producing a P-Q-R-S-T
waveform with heart-rate variability and respiratory modulation. The mapping from ECG state to 3D
Left Coronary Ostium (LCA) displacement and aortic-valve hemodynamic phase below is OUR OWN synthetic,
hand-tuned test signal in the human aortic-root frame (origin (0,0,0) = Aortic Valve Annulus centre, mm),
NOT a clinically validated biomechanical heart model.

Frames are OpenIGTLink v2 TRANSFORM messages (58-byte header + 48-byte body = 106 bytes) using the
disclosed application-specific packing described in pack_openigtlink_transform().
"""

from __future__ import annotations

import math
import struct
import time
from dataclasses import dataclass

# Standard McSharry et al. (2003) P, Q, R, S, T morphological parameters
_THETA_I = (-math.pi / 3.0, -math.pi / 12.0, 0.0, math.pi / 12.0, math.pi / 2.0)
_A_I = (1.2, -5.0, 30.0, -7.5, 0.75)
_B_I = (0.25, 0.1, 0.1, 0.1, 0.4)


@dataclass
class CardiacState:
    t_sec: float
    ecg_mv: float
    vessel_x_mm: float       # Left Coronary Ostium (LCA) X in Aortic-Root mm frame
    vessel_y_mm: float       # Left Coronary Ostium (LCA) Y in Aortic-Root mm frame
    vessel_z_mm: float       # Left Coronary Ostium (LCA) Z above Aortic Annulus (mm)
    heart_rate_bpm: float
    arrhythmia: bool
    lv_pressure_mmhg: float = 80.0
    ao_pressure_mmhg: float = 85.0
    valve_open_frac: float = 0.0
    cycle_phase_rad: float = 0.0


class McSharryHeartModel:
    """3-ODE dynamical cardiac model (McSharry & Clifford, PhysioNet ECGSYN) mapped to Aortic Root motion."""

    def __init__(self, base_bpm: float = 72.0) -> None:
        self.x = 1.0
        self.y = 0.0
        self.z = 0.04
        self.t = 0.0
        self.base_bpm = base_bpm
        self.arrhythmia_active = False

    def _deriv(self, x: float, y: float, z: float, t: float, omega: float) -> tuple[float, float, float]:
        alpha = 1.0 - math.sqrt(x * x + y * y)
        theta = math.atan2(y, x)
        dx = alpha * x - omega * y
        dy = alpha * y + omega * x
        z0 = 0.005 * math.sin(2.0 * math.pi * 0.25 * t)  # 0.25 Hz respiratory baseline wander
        dz = -(z - z0)
        for ti, ai, bi in zip(_THETA_I, _A_I, _B_I):
            dth = (theta - ti + math.pi) % (2.0 * math.pi) - math.pi
            dz -= ai * dth * math.exp(-(dth * dth) / (2.0 * bi * bi))
        return dx, dy, dz

    def step(self, dt: float = 0.01) -> CardiacState:
        bpm = self.base_bpm + 4.0 * math.sin(2.0 * math.pi * 0.25 * self.t)
        if self.arrhythmia_active:
            bpm += 65.0 + 18.0 * math.sin(2.0 * math.pi * 3.2 * self.t)
        omega = 2.0 * math.pi * (bpm / 60.0)

        # RK4 integration
        k1 = self._deriv(self.x, self.y, self.z, self.t, omega)
        k2 = self._deriv(self.x + 0.5 * dt * k1[0], self.y + 0.5 * dt * k1[1], self.z + 0.5 * dt * k1[2], self.t + 0.5 * dt, omega)
        k3 = self._deriv(self.x + 0.5 * dt * k2[0], self.y + 0.5 * dt * k2[1], self.z + 0.5 * dt * k2[2], self.t + 0.5 * dt, omega)
        k4 = self._deriv(self.x + dt * k3[0], self.y + dt * k3[1], self.z + dt * k3[2], self.t + dt, omega)

        self.x += (dt / 6.0) * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
        self.y += (dt / 6.0) * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
        self.z += (dt / 6.0) * (k1[2] + 2 * k2[2] + 2 * k3[2] + k4[2])
        self.t += dt

        theta = math.atan2(self.y, self.x)
        resp_mm = 2.4 * math.sin(2.0 * math.pi * 0.25 * self.t)
        systole = max(-0.5, min(1.8, self.z * 22.0))

        # Left Coronary Ostium (LCA) in Aortic-Root frame (mm):
        # Resting ~10.0 mm superior (+Z) and 11.0 mm lateral (-X) to Aortic Valve Annulus (0,0,0).
        # During ventricular systole, the aortic root contracts inward (+X) and descends (-Z).
        vx = -11.0 + 4.2 * systole
        vy = 0.0 + 2.2 * systole + resp_mm
        vz = 10.0 - 2.1 * systole + 1.2 * math.sin(theta)

        # Synthetic Wiggers hemodynamic phase (theta in [0, pi/2] corresponds to ventricular ejection after R-wave)
        eject = math.exp(-((theta - 0.62) ** 2) / (2.0 * 0.34 ** 2))
        lv_p = 10.0 + 114.0 * eject
        ao_p = 78.0 + 44.0 * eject + 6.0 * math.exp(-((theta - 1.25) ** 2) / (2.0 * 0.18 ** 2))  # dicrotic notch
        valve_open = max(0.0, min(1.0, (lv_p - ao_p + 6.0) / 14.0)) if eject > 0.22 else 0.0

        return CardiacState(
            t_sec=round(self.t, 4),
            ecg_mv=round(self.z * 25.0, 3),
            vessel_x_mm=round(vx, 3),
            vessel_y_mm=round(vy, 3),
            vessel_z_mm=round(vz, 3),
            heart_rate_bpm=round(bpm, 1),
            arrhythmia=self.arrhythmia_active,
            lv_pressure_mmhg=round(lv_p, 1),
            ao_pressure_mmhg=round(ao_p, 1),
            valve_open_frac=round(valve_open, 3),
            cycle_phase_rad=round(theta, 4),
        )


def pack_openigtlink_transform(
    device_name: str,
    tx: float,
    ty: float,
    tz: float,
    q1: float = 0.0,
    q2: float = 0.0,
    q3: float = 6.0,
    ts: float | None = None,
    fixture_enabled: bool = True,
    predict: bool = True,
    balloon_cmd_atm: float = 0.0,
) -> bytes:
    """Encode an OpenIGTLink v2 TRANSFORM message (58-byte header + 48-byte body = 106 bytes).

    DISCLOSED APPLICATION-SPECIFIC PACKING:
      - floats 0..2 : steerable catheter commands (flex_pitch_deg, flex_yaw_deg, insert_mm)
      - float  3    : fixture-OFF flag (0.0 = QNX fixture ON, 1.0 = fixture OFF)
      - float  4    : predictor flag   (1.0 = +30 ms alpha-beta ON, 0.0 = measured-only)
      - float  5    : commanded deployment balloon pressure (0.0..6.0 atm)
      - floats 9..11: measured Left Coronary Ostium (LCA) 3D position [mm] in aortic-root frame
    The rotation block is therefore NOT a rigid-body rotation matrix.
    """
    version = 2
    msg_type = b"TRANSFORM".ljust(12, b"\x00")
    dev_name = device_name.encode("ascii")[:20].ljust(20, b"\x00")
    now = time.time() if ts is None else float(ts)
    ts_sec = int(now)
    ts_frac = int((now - ts_sec) * (1 << 32)) & 0xFFFFFFFF
    body_size = 48
    crc = 0

    header = struct.pack(">H12s20sIIQQ", version, msg_type, dev_name, ts_sec, ts_frac, body_size, crc)
    body = struct.pack(
        ">12f",
        q1, q2, q3,
        0.0 if fixture_enabled else 1.0, 1.0 if predict else 0.0, float(balloon_cmd_atm),
        0.0, 0.0, 1.0,
        tx, ty, tz,
    )
    return header + body
