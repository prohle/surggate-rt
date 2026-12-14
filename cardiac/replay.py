"""Naghavi 0D hemodynamics. Position mapping and rate stress are synthetic."""
import csv
import math
from pathlib import Path
from mcsharry_igtl import McSharryHeartModel

with Path(__file__).with_name("naghavi.csv").open() as stream:
    BEAT = tuple(tuple(map(float, row)) for row in list(csv.reader(stream))[1:])
PEAK = max(row[3] for row in BEAT)


def sample(phase):
    x = (phase % 1) * len(BEAT)
    i = math.floor(x)
    a, b = BEAT[i % len(BEAT)], BEAT[(i+1) % len(BEAT)]
    return tuple(u+(v-u)*(x-i) for u, v in zip(a, b))


def position(volume):
    dr = (750*volume/math.pi)**(1/3) - (750*75/math.pi)**(1/3)
    return -11-0.8*dr, 0., 10+0.6*dr


class Replay(McSharryHeartModel):
    def __init__(self):
        super().__init__(60)
        self.phase = 0.

    def step(self, dt=0.01):
        if not 0 < dt <= 0.1:
            raise ValueError("Invalid simulation step")
        # ECG is only an illustrative electrical overlay.
        state = super().step(dt)
        speed = 2 if self.arrhythmia_active else 1
        self.phase = (self.phase + speed*dt) % 1
        v, lv, ao, flow = sample(self.phase)
        state.vessel_x_mm, state.vessel_y_mm, state.vessel_z_mm = position(v)
        state.lv_pressure_mmhg, state.ao_pressure_mmhg = lv, ao
        state.lv_volume_ml = v
        state.valve_open_frac = flow / PEAK
        state.cycle_phase_rad = math.remainder(2*math.pi*self.phase, 2*math.pi)
        state.heart_rate_bpm = speed*60
        state.source = "ModularCirc 0.3.0 / Naghavi • synthetic 3D"
        return state
