"""Simulated 4-Axis Robotic Steerable Transcatheter Drive & Electro-Hydraulic Balloon Plant.

Models the electromechanical actuator boundary between the QNX 8.0 virtual-fixture gate and a
steerable transcatheter aortic valve delivery handle (explicitly SIMULATED hardware, using standard
Collaborative Robotics Toolkit [CRTK] state naming: `servo_jp`, `measured_js`, `measured_cp`,
`operating_state`):

  Axis 0 : Pull-wire pitch flexion wheel   [deg]  (tau = 30 ms servo lag, +/-120 deg/s slew limit)
  Axis 1 : Pull-wire yaw/roll stage        [deg]  (tau = 30 ms servo lag, +/-120 deg/s slew limit)
  Axis 2 : Linear lead-screw insertion     [mm]   (tau = 30 ms servo lag, 40 mm/s slew, 4096 cpr encoder)
  Axis 3 : Electro-hydraulic balloon pump  [atm]  (0..6.0 atm; fast-vent solenoid dumps to 0 atm on
                                                   QNX balloon_inhibited or supervisor ESTOP)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

SHEATH_EXIT_Z_MM = 32.0
CATH_FLEX_LEN_MM = 26.0
ENCODER_COUNTS_PER_MM = 2048  # 2 mm pitch ball-screw with 4096 cpr quadrature encoder


def continuum_fk_mm(pitch_deg: float, yaw_deg: float, insert_mm: float) -> list[float]:
    px = math.radians(pitch_deg)
    py = math.radians(yaw_deg)
    theta = math.hypot(px, py)
    if theta < 1e-6:
        return [0.0, 0.0, round(SHEATH_EXIT_Z_MM - (CATH_FLEX_LEN_MM + insert_mm), 2)]
    ux, uy = px / theta, py / theta
    arc_r = (CATH_FLEX_LEN_MM / theta) * (1.0 - math.cos(theta))
    arc_z = (CATH_FLEX_LEN_MM / theta) * math.sin(theta)
    rho = arc_r + insert_mm * math.sin(theta)
    z_drop = arc_z + insert_mm * math.cos(theta)
    return [round(rho * ux, 2), round(rho * uy, 2), round(SHEATH_EXIT_Z_MM - z_drop, 2)]


@dataclass
class RoboticCatheterPlant:
    """Simulated electromechanical catheter drive carriage with 30 ms actuation time constant."""

    tau_servo_s: float = 0.030
    measured_js: list[float] = field(default_factory=lambda: [0.0, 0.0, 6.0])  # [pitch_deg, yaw_deg, insert_mm]
    balloon_measured_atm: float = 0.0
    stent_deployed_frac: float = 0.0  # plastic cobalt-chromium stent expansion memory (0 = crimped 7.5mm, 1 = expanded 24mm)

    def reset_valve(self) -> None:
        self.balloon_measured_atm = 0.0
        self.stent_deployed_frac = 0.0

    def step(
        self,
        dt_s: float,
        cmd_joints: list[float],
        qnx_safe_joints: list[float],
        balloon_cmd_atm: float,
        balloon_safe_atm: float,
        balloon_inhibited: bool,
        qnx_actuator_state: str,
    ) -> dict:
        estop = qnx_actuator_state != "RUN"
        operating_state = "FAULT_ESTOP" if estop else "ENABLED"

        # When QNX supervisor holds ESTOP, electromagnetic brakes lock axes in place and fast-vent dumps balloon
        if not estop:
            alpha = min(1.0, dt_s / max(1e-3, self.tau_servo_s))
            slew_limits = (120.0 * dt_s, 120.0 * dt_s, 40.0 * dt_s)
            for i in range(3):
                err = qnx_safe_joints[i] - self.measured_js[i]
                step_i = max(-slew_limits[i], min(slew_limits[i], alpha * err))
                self.measured_js[i] += step_i

        fast_vent = estop or balloon_inhibited
        if fast_vent:
            # Fast-vent relief solenoid dumps hydraulic balloon pressure rapidly
            self.balloon_measured_atm = max(0.0, self.balloon_measured_atm - 18.0 * dt_s)
        else:
            # Motorized inflation syringe ramps toward QNX-approved target pressure
            p_err = balloon_safe_atm - self.balloon_measured_atm
            self.balloon_measured_atm += max(-6.0 * dt_s, min(4.5 * dt_s, p_err * min(1.0, dt_s / 0.12)))

        # Cobalt-chromium stent undergoes irreversible plastic radial expansion once balloon exceeds 1.5 atm
        if self.balloon_measured_atm > 1.0:
            target_exp = min(1.0, max(0.0, (self.balloon_measured_atm - 0.8) / 5.0))
            self.stent_deployed_frac = max(self.stent_deployed_frac, target_exp)

        bend_mag = math.hypot(self.measured_js[0], self.measured_js[1])
        wire_tension_n = 1.4 + 0.22 * bend_mag  # simulated pull-wire tendon tension [N]
        measured_cp = continuum_fk_mm(self.measured_js[0], self.measured_js[1], self.measured_js[2])
        stent_od_mm = 7.5 + 16.5 * self.stent_deployed_frac  # 7.5 mm crimped (22.5F/14F expandable sheath) -> 24.0 mm deployed

        return {
            "simulated_hardware": True,
            "crtk_operating_state": operating_state,
            "brakes_engaged": estop,
            "solenoid_fast_vent": fast_vent,
            "servo_jp_cmd": [round(v, 2) for v in cmd_joints],
            "servo_jp_qnx": [round(v, 2) for v in qnx_safe_joints],
            "measured_js": [round(v, 2) for v in self.measured_js],
            "measured_cp_mm": measured_cp,
            "wire_tension_n": round(wire_tension_n, 2),
            "encoder_counts": [
                int(round(self.measured_js[0] * 114.0)),
                int(round(self.measured_js[1] * 114.0)),
                int(round(self.measured_js[2] * ENCODER_COUNTS_PER_MM)),
            ],
            "balloon_cmd_atm": round(balloon_cmd_atm, 2),
            "balloon_qnx_atm": round(balloon_safe_atm, 2),
            "balloon_measured_atm": round(self.balloon_measured_atm, 2),
            "stent_deployed_frac": round(self.stent_deployed_frac, 3),
            "stent_diameter_mm": round(stent_od_mm, 1),
        }
