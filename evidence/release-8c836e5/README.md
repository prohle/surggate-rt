# QNX release verification for 8c836e5

All six attempts ran from the same clean [source revision](https://github.com/prohle/surggate-rt/tree/8c836e548a3efcc232b5d901d775ee028a70d7b1) on disposable QNX 8.0 x86-64 QEMU guests. See [the run index](results.json) and each revision and source manifest. The two Studio builds have [identical binary hashes](repeat/instrumented.txt). The demo uses earlier recordings, so timing observations differ.

## A second stop after rearming

The [first Studio soak](soak/soak.jsonl) completed six sustained recoveries. During the seventh, a loop stall, PID 856066 rearmed. The [guest log](soak/session.log) then shows another watchdog timeout with a **33.157 ms** pulse gap and a new PID. The [host reader failed](soak/soak.err) while decoding a reply. The cause of the pulse gap is unresolved.

The [repeat](repeat/soak.jsonl) completed all 12 recoveries across three rounds of silence, kill, loop stall and freeze. Each had 500 more consecutive RUN replies at a requested 100 Hz. The soak checks the frame sequence, guest policy, PID and trip count. The log retains status snapshots and counters for each block. There are no individual per-frame timestamps in this soak. Both attempts use the same timeout and recovery assertions. One passing minute of continued traffic does not establish a reliability rate.

## Independent experiments

- [Baseline](standard/) passed seven unit tests, sixteen live edge checks, all thirteen scripted fault trials and both 6,000-frame replays.
- [Instrumented timeline](timeline/timeline.json) measured command holds of 29.842 ms on stall and 43.654 ms on freeze. Each replacement returned another 60 RUN replies over at least 500 ms. The freeze missed the simulated margin at 2×. This run uses a separate probe build.
- [Paired result](comparison.json) reproduced 208 sphere holds and 21 capsule holds on the same 1,152 requests. Among 944 shared releases the lower bound on mean correction reduction is 69.82%.

Run from the root of this evidence branch.

```bash
d=evidence/release-8c836e5
diff "$d/soak/instrumented.txt" "$d/repeat/instrumented.txt"
python3 evaluation/check_timeline.py "$d/timeline" | diff "$d/timeline/timeline.json" -
PYTHONPATH=evaluation python3 - <<'PY'
from pathlib import Path
import json
from check_sweep import compare, decisions
d = Path('evidence/release-8c836e5')
decisions(d/'sphere', 'cycle')
decisions(d/'capsule', 'capsule')
assert compare(d) == json.loads((d/'comparison.json').read_text())
PY
```

The [codelab](../../docs/codelab.md) covers fresh runs. This branch includes decoded trace markers, output logs and build manifests. Local checkout prefixes were removed from error paths. Executables, guest images and raw kernel captures are excluded. This lab makes no clinical or physical safety claim.
