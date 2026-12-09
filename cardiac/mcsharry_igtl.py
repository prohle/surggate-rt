"""McSharry ECGSYN-driven synthetic coronary motion trajectory + OpenIGTLink v2 framing.

ECGSYN (McSharry et al., 2003, IEEE TBME) is an ECG model: three coupled ODEs producing a P-Q-R-S-T
waveform with heart-rate variability and respiratory modulation. The mapping from the ECG state to a
3D coronary-vessel displacement implemented below is OUR OWN synthetic, hand-tuned mapping. It is a
test-signal generator for the controller, NOT a validated biophysical model of cardiac mechanics.

Frames are OpenIGTLink v2 TRANSFORM messages (58-byte header + 48-byte body) using the disclosed
application-specific packing described in pack_openigtlink_transform().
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
    vessel_x_mm: float
    vessel_y_mm: float
    vessel_z_mm: float
    heart_rate_bpm: float
    arrhythmia: bool


class McSharryHeartModel:
    """3-ODE dynamical cardiac model (McSharry & Clifford, PhysioNet ECGSYN)."""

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
        # Heart rate with respiratory sinus arrhythmia + optional sudden tachycardia/arrhythmia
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

        # Map electromechanical contraction (z) + respiratory drift to 3D coronary artery displacement (mm)
        resp_mm = 3.2 * math.sin(2.0 * math.pi * 0.25 * self.t)
        systole = max(-0.5, min(1.8, self.z * 22.0))
        vx = 18.0 + 4.5 * systole
        vy = 12.0 + 2.8 * systole + resp_mm
        vz = 6.0 + 1.9 * math.sin(math.atan2(self.y, self.x))

        return CardiacState(
            t_sec=round(self.t, 4),
            ecg_mv=round(self.z * 25.0, 3),
            vessel_x_mm=round(vx, 3),
            vessel_y_mm=round(vy, 3),
            vessel_z_mm=round(vz, 3),
            heart_rate_bpm=round(bpm, 1),
            arrhythmia=self.arrhythmia_active,
        )


def pack_openigtlink_transform(
    device_name: str,
    tx: float,
    ty: float,
    tz: float,
    q1: float = 0.0,
    q2: float = 0.0,
    q3: float = 0.0,
    ts: float | None = None,
    fixture_enabled: bool = True,
    predict: bool = True,
) -> bytes:
    """Encode an OpenIGTLink v2 TRANSFORM message (58-byte header + 48-byte body = 106 bytes).

    DISCLOSED APPLICATION-SPECIFIC PACKING: the measured vessel position goes in the translation
    column (body floats 9..11) and the arm joint commands (q1 deg, q2 deg, q3 mm) occupy body floats
    0..2, i.e. the first row of the rotation block. The rotation block is therefore NOT a valid
    rigid-body rotation. `ts` is the acquisition time of the measurement in seconds (simulation time
    when driving from the ECGSYN model); defaults to wall-clock time.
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
        0.0 if fixture_enabled else 1.0, 1.0 if predict else 0.0, 0.0,
        0.0, 0.0, 1.0,
        tx, ty, tz,
    )
    # NOTE: floats 3..5 carry controller mode words in this application-specific packing:
    #   float3 = fixture-OFF flag (0 = fixture on), float4 = predictor on (1) / off (0).
    # Floats 9..11 are the measured vessel position (mm); floats 0..2 are the joint commands.
    return header + body
