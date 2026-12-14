# Fixed command age versus geometric expiry

Declared before capture. Run two sequential six-case campaigns on fresh QNX 8.0 x86-64 QEMU snapshots. The [order](plan.txt) rotates the policy order between poses. Reproduce with `bash qnx/age/run.sh` after [guest setup](../../docs/codelab.md). Keep all attempts. An interrupted run is inconclusive.

Use identical heartbeat, acceptance validation, ownership, 8 ms reserve and recovery rules in one test binary. All policies use the earlier of the 30 ms heartbeat deadline and their own acceptance-based deadline. Fixed policies deduct the reserve from constant 34 and 52 ms budgets, yielding **26 and 44 ms**. The adaptive policy deducts it from the checked per-command horizon. Never deploy these experimental controls on hardware.

Replay the same first three archived commands. At sequence four use the archived phase-6 vector (near) or a synthetic 30° retreat (far) at that same phase. Hold position in the synthetic 2× envelope. Request progress pulses at ages 5 through 35 ms in 5 ms increments. Request the same new retreat command at 40 ms. Expiry before renewal retires the controller. For a renewal the harness ends observation immediately after command five. Measure age of command four at withdrawal or replacement grant. Check all 63 recovery grants.

The two engineering objectives are to schedule withdrawal at the near pose by 26 ms to preserve the full reserve and to remain continuously authorized through the planned far renewal. Expect a tie between fixed 26 ms and adaptive on the near objective. Expect fixed 44 ms to allow both renewals and to show a clearance violation at 40 ms in the near case. Require an actual interval witness for that claim. Report actual timing separately from scheduled limits.

This isolates the supervisor on a scripted channel. Live Studio's additional 25 ms input timeout would interrupt the 40 ms gap. This experiment cannot demonstrate a throughput benefit in that configuration. The comparison concerns a single pose-independent timeout, not other state-dependent policies. Both goals and the chosen poses are constructed tests. They do not establish clinical benefit or the frequency of either case.

## Recorded results

Both campaigns ran revision `34a33c2` on QNX 8.0 x86-64 QEMU with the same binary digest. Each entry gives command age in ms at withdrawal or replacement grant, in [first](../../evidence/age/first/report.json) / [repeat](../../evidence/age/second/report.json) order.

| Acceptance-based limit | Near target | Farther away |
|---|---|---|
| Fixed 26 ms | Withdrew 26.108 / 26.928 | Withdrew 26.884 / 26.960 |
| Fixed 44 ms | Renewed 41.361 / 41.158 | Renewed 41.143 / 41.250 |
| Geometric 26 / 52 ms | Withdrew 26.901 / 27.368 | Renewed 40.960 / 41.178 |

The short fixed rule acted sooner near the target in both runs. Only the geometric rule preserved the near reserve **in its scheduled deadline** while admitting both far renewals. The observed delay after expiry consumed part of the assumed 5 ms reaction budget. For the long fixed rule the near command remained active at 40 ms, when interval arithmetic bounded modeled clearance above by **1.651154 mm**. Each of the 12 trials also completed the 63-command replacement sequence. The harness deliberately retires controllers even after successful renewal.

[Inspect the slider and download the combined results](https://prohle.github.io/surggate-rt/). Reconstruct both captures, check corruptions and verify the combined page locally with Python 3.11+ and GNU patch from the repository root.

```sh
python3 evaluation/test_age.py
python3 evaluation/build_review.py --check
```

[Raw first run](../../evidence/age/first/events.txt) · [Raw repeat](../../evidence/age/second/events.txt) · [Interval verifier](../../evaluation/age.py) · [Proof scope](../../docs/assurance.md)
