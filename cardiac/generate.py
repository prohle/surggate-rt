"""Rebuild the bundled 1 s ventricular replay, with no network access."""
from pathlib import Path
from importlib.metadata import version
import numpy as np
from ModularCirc.Models.NaghaviModel import NaghaviModel, TEMPLATE_TIME_SETUP_DICT
from ModularCirc.Solver import Solver

if version("ModularCirc") != "0.3.0":
    raise RuntimeError("Expected ModularCirc 0.3.0")
model = NaghaviModel(TEMPLATE_TIME_SETUP_DICT.copy(), suppress_printing=True)
solver = Solver(model)
solver.setup(method="BDF")
solver.solve()
if not solver.converged:
    raise RuntimeError("No convergence")
data = model.all_sv_data[["v_lv", "p_lv", "p_ao", "q_av"]].to_numpy()
last = np.flatnonzero(data[:, 0] > 0)[-1]
if last % 1000 or last < 2000:
    raise RuntimeError(last)
cycle = data[last-1000:last:10]
delta = np.abs(cycle - data[last-2000:last-1000:10]).max(axis=0)
print("cycles, min, max, change", last//1000, cycle.min(0), cycle.max(0), delta)
if not np.isfinite(cycle).all() or cycle[:, 0].min() <= 0 or delta[:3].max() > 1:
    raise RuntimeError("Unexpected replay")
Path(__file__).with_name("naghavi.csv").write_bytes(
    ("v_lv,p_lv,p_ao,q_av\n" + "".join(",".join(f"{x:.8f}" for x in row) + "\n"
                                       for row in cycle)).encode("ascii"))
