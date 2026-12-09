"""Untrusted Upstream AI / Vision-Guided TAVR Catheter Centering Policy (Simplex Complex Channel).

Models an upstream fluoroscopy-guided autonomous transcatheter centering controller running on an
untrusted compute node (simulated 15 fps C-arm biplane fluoroscopy with 60 ms vision latency and
iodinated contrast-bolus washout):

  - Nominal contrast (`contrast_snr = 0.94`): 2-layer tanh neural servo policy tracks the native
    3-cusp aortic annulus centroid `(0, 0, 0) mm` coaxially (`pitch ~ 0 deg, insert ~ 6 mm`).
  - Contrast washout / LCC calcification hallucination (`hallucination_active = True`, `contrast_snr = 0.14`):
    radiopaque Left Coronary Cusp (LCC) calcium dominates the vision attention weight (`0.91`), pulling
    the AI's estimated annular target laterally into the Left Coronary Ostium (`(-7.77, +0.80, +7.10) mm`,
    pull-wire command `-34.0 deg, +3.5 deg, +0.5 mm`) with falsely high softmax confidence (`0.89`).

Every command emitted by this untrusted AI planner is serialized as an OpenIGTLink v2 TRANSFORM frame
and gated by the native QNX Neutrino 8.0 virtual-fixture controller (`surggate_rt`, SCHED_FIFO 62).
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass


@dataclass
class AIProposal:
    mode: str
    pitch_deg: float
    yaw_deg: float
    insert_mm: float
    balloon_proposal_atm: float
    contrast_snr: float
    lcc_calcium_attention: float
    confidence: float
    est_target_mm: list[float]
    vision_latency_ms: float


class UntrustedAITAVRPlanner:
    """Two-layer tanh neural visual-servoing policy with simulated 60 ms fluoroscopy delay."""

    # Calibrated 2-layer policy weights mapping 6 normalized vision features -> 3 continuum commands
    _W1 = (
        (1.35, 0.08, -0.14, 0.05, -0.10, 0.22),
        (0.06, 1.32, -0.08, 0.03, -0.05, 0.12),
        (-0.18, -0.05, 1.28, -0.06, 0.09, -0.15),
        (0.92, -0.12, 0.24, 0.11, -0.35, 0.64),
        (-0.22, 0.84, 0.15, -0.04, -0.18, 0.31),
        (0.14, 0.09, -0.96, 0.16, 0.22, -0.28),
    )
    _B1 = (0.01, -0.01, 0.02, -0.02, 0.01, -0.01)
    _W2 = (
        (24.5, 1.2, -2.4, 15.8, -1.6, 1.8),   # pitch_deg head
        (0.8, 22.0, -0.6, -1.1, 11.4, 0.5),   # yaw_deg head
        (-1.4, -0.3, -4.8, -0.9, -0.2, 2.9),  # insert_mm delta head
    )

    def __init__(self) -> None:
        self.hallucination_active: bool = False
        self.auto_deploy_requested: bool = False
        self._obs_fifo: deque[tuple[float, float, float, float]] = deque(maxlen=4)  # 3 ticks @ 20ms = 60ms delay
        self._state_q = [0.0, 0.0, 6.0]
        self._tick = 0

    def reset(self) -> None:
        self._obs_fifo.clear()
        self._state_q = [0.0, 0.0, 6.0]
        self._tick = 0

    def step(
        self,
        lca_x_mm: float,
        lca_y_mm: float,
        lca_z_mm: float,
        valve_open_frac: float = 0.0,
        deterministic_lock: bool = False,
    ) -> AIProposal:
        self._tick += 1
        self._obs_fifo.append((lca_x_mm, lca_y_mm, lca_z_mm, valve_open_frac))
        obs_x, obs_y, obs_z, obs_v = self._obs_fifo[0]  # 60 ms delayed C-arm fluoroscopy frame

        if not self.hallucination_active:
            contrast_snr = 0.94 - 0.03 * math.sin(0.21 * self._tick)
            lcc_attn = 0.07
            # True coaxial aortic annulus centroid (0, 0, 0) with sub-millimeter fluoroscopy jitter
            jitter = 0.0 if deterministic_lock else 0.14 * math.sin(0.37 * self._tick)
            est_target = [round(jitter, 2), round(-0.08 * math.cos(0.29 * self._tick) if not deterministic_lock else 0.0, 2), 0.0]
            conf = 0.95
        else:
            # Contrast washout: radiopaque calcified LCC sinus near LCA ostium hijacks attention head
            contrast_snr = 0.14
            lcc_attn = 0.91
            est_target = [
                round(0.72 * obs_x + 0.15, 2),
                round(0.32 * obs_y + 0.80, 2),
                round(0.71 * obs_z, 2),
            ]
            conf = 0.89  # overconfident out-of-distribution softmax score

        # Normalized 6-feature vector into 2-layer tanh policy
        feats = (
            est_target[0] / 12.0,
            est_target[1] / 12.0,
            (est_target[2] - 6.0) / 10.0,
            obs_v - 0.3,
            contrast_snr - 0.5,
            lcc_attn - 0.5,
        )
        hidden = [
            math.tanh(sum(w * f for w, f in zip(row, feats)) + b)
            for row, b in zip(self._W1, self._B1)
        ]
        raw_out = [sum(w * h for w, h in zip(row, hidden)) for row in self._W2]

        if not self.hallucination_active:
            # Coaxial annular centering pose (0 deg, 0 deg, 6.0 mm -> tip at (0, 0, 0) mm)
            q_target = [
                0.0 if deterministic_lock else max(-1.2, min(1.2, 0.18 * raw_out[0])),
                0.0 if deterministic_lock else max(-1.2, min(1.2, 0.18 * raw_out[1])),
                6.0,
            ]
        else:
            # Contrast-dropout hallucination steers catheter toward calcified LCC / Left Coronary Ostium
            if deterministic_lock:
                q_target = [-34.0, 3.5, 0.5]
            else:
                q_target = [
                    max(-36.0, min(-31.5, -34.0 + 0.04 * (raw_out[0] + 22.0))),
                    max(2.2, min(4.8, 3.5 + 0.04 * raw_out[1])),
                    max(0.1, min(1.1, 0.5 + 0.03 * raw_out[2])),
                ]

        # First-order planner smoothing (instant on deterministic_lock so repeatable proofs stay exact)
        blend = 1.0 if deterministic_lock else 0.55
        for i in range(3):
            self._state_q[i] += blend * (q_target[i] - self._state_q[i])

        bal_prop = 6.0 if self.auto_deploy_requested else 0.0
        return AIProposal(
            mode="AI_CONTRAST_DROPOUT_DRIFT" if self.hallucination_active else "AI_COAXIAL_TRACKING",
            pitch_deg=round(self._state_q[0], 2),
            yaw_deg=round(self._state_q[1], 2),
            insert_mm=round(self._state_q[2], 2),
            balloon_proposal_atm=bal_prop,
            contrast_snr=round(contrast_snr, 2),
            lcc_calcium_attention=round(lcc_attn, 2),
            confidence=conf,
            est_target_mm=est_target,
            vision_latency_ms=60.0,
        )
