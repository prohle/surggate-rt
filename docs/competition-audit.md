# What would make SurgGate stand out?

Audit of 3b379bd on December 14, 2026. The [rules](https://qnx.devpost.com/rules) give equal weight to implementation, design, impact and innovation. The opportunity is to make one engineering decision easy to inspect.

**If the robot stops receiving corrections, how long does the last command still clear the moving target? How do you know the controller actually recovered?**

[SOFA](https://www.sofa-framework.org/applications/plugins/timoshenko-beam-catheters/) already simulates flexible catheters. [QNX High Availability](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.prog/topic/process_High_Availability.html) already supports monitoring and recovery. The contribution here is a reproducible experiment connecting a commanded point, control-loop progress, simulated actuator authority and evidence a reviewer can independently recalculate. There is no head-to-head superiority test or evidence of worldwide novelty.

## An experiment a judge can challenge

Suppose each accepted point stays fixed longer than intended while the replay continues. At 2×, ask what happens at **35 ms**. With prediction disabled at least one command has already missed the 2 mm margin by then. With prediction enabled every accepted command still meets the margin throughout that interval. At 1× there is no demonstrated gain. This is a counterfactual stress test of logged outputs. The software did not deliberately keep the actuator armed through those intervals.

| Replay | Prediction | All points clear through | At least one miss by | Witness frame within rate (zero-based) |
|---|---|---:|---:|---:|
| 1× | Off and on | 61.368 ms | 61.369 ms | 505 |
| 2× | Off | 32.258 ms | 32.259 ms | 503 |
| 2× | On | 42.784 ms | 42.785 ms | 501 |

Run `python3 evaluation/audit_horizon.py` from the repository root with Python 3.11+. Compare with [the saved result](../evidence/review/horizon.json). The script verifies both base certificates, groups identical phase and joint tuples, and extends each window through all intervening knots and a linearly interpolated final volume. The [segment proof](proof.md) bounds the continuous minimum. A miss needs an actual point with a squared-distance upper bound below 36 mm². A failed lower bound alone is inconclusive. Bisection works because an earlier miss remains in every longer interval. Both captures must agree.

Subtracting 32.259 from 42.784 gives **at least 10.525 ms** of extra modeled hold time at 2×. The microsecond bracket quantifies arithmetic resolution only. There are just 100 distinct phase and command pairs per mode at 2× and 200 at 1×. This one simulated beat cannot establish performance for patients, unseen trajectories, a moving tool or physical stopping.

## Review findings in priority order

1. **A return to RUN can be brief.** A clean QNX 8.0 QEMU run passed seven unit and sixteen live checks, then failed during the third freeze. [The actual status reply](../evidence/review/retrip.json) shows rearm at 16761.582 ms and another watchdog stop at 16792.141 ms. The 30.559 ms difference is between log events. The cause of the missed heartbeat remains unresolved. A [second fresh guest](../evidence/review/retry.jsonl) passed all 13 fault trials, trace collection and both 6,000-frame reports matched the archived JSON byte for byte. Keep the archived 20 freeze results scoped to those two series. Extend [the test](../tests/watchdog.py) to report sustained recovery over a declared interval of continued valid traffic, unexpected trips and all aborted attempts. Do not relax the timeout to pass.
2. **The time bases are separate.** [The controller](../qnx/src/surggate_rt.c) checks local silence around socket polling. [Studio](../studio/server.py) skips late releases but advances model time by a fixed step per update. [The watchdog](../qnx/src/surggate_supervisor.c) measures time since a received pulse. None measures command age at the instant of stop. Record the last verified command ID, its guest monotonic acceptance time and the same-clock stop event in each trace. Report the gap separately from injection latency. Never infer deadline compliance by subtracting times from separate experiments.
3. **A process can live while its control loop stalls.** The existing STALL injection is a strong demo. Add a controlled comparison showing a separate health thread still ticking while control progress stops. Keep the actual protection active in both cases. Show the three confirmation frames and who owns RUN. The supervisor checks heartbeat freshness, while the controller counts qualifying frames. Independent supervisor geometry verification is outside this design.
4. **The UI can show two different moments.** [The dashboard](../studio/lab.html) polls command and supervisor state independently. The host accepts cached ticks for 250 ms. Label controller replies as historical with age, show the supervisor as authoritative and flag disagreements. A useful offline exercise would let judges predict the result at 35 ms and inspect the limiting frame.
5. **Impact needs a user test.** Give an engineer an unlabeled pause, freeze and loop stall. Measure diagnosis time and accuracy with basic logs and with the lab. Ask what evidence would change a release decision. A freeze and a stall can share the same watchdog signature. Allow “insufficient evidence” unless an independent thread observation or trace distinguishes them. Make no cost or time-savings claim until measured.

## Checks performed

Built with qcc and gcc. Passed seven host unit tests, fifteen Linux edge checks, both Linux replays, evidence and trace-viewer checks, four certificate tests and both recorded command certificates. Native results are reported above. The audit added offline analysis only. The controller, supervisor, guest thresholds and reviewed video remain unchanged.
