# SurgGate-RT

A simulated catheter robot freezes. Its tip stays still, but the heart keeps moving. The watchdog responds in under 28 ms, yet the gap falls below the required 2 mm. SurgGate-RT lets engineers reproduce this failure on QNX 8.0 in QEMU before connecting a motor. A separate supervisor checks the returned joints and withdraws permission at the earlier of the heartbeat deadline and the command’s clearance deadline.

**[Watch the 2:59 demo](https://www.youtube.com/watch?v=ucWoZ4atXrg)** · [Devpost entry](https://devpost.com/software/surggate-rt) · **[Compare fixed timers and command leases](https://prohle.github.io/surggate-rt/)** · [Raw runs and reproduction](qnx/age/README.md) · [Proof and assumptions](docs/assurance.md)

## Two positions, two deadlines

A 26 ms timer starting at command acceptance withdrew sooner than the lease near the target in both QNX runs. Farther away, it interrupted both renewals. A 44 ms timer allowed both poses to renew but missed the near clearance margin. The geometric rule scheduled **26 ms near and 52 ms far**, meeting both objectives in this two-pose test. All three rules shared a 30 ms watchdog. This isolated comparison excludes Studio’s 25 ms input timeout. All motion and stopping are simulated.

## Original freeze trace

The simulated stop came **27.881 ms after freeze injection**. That interval alone omits the time the command had already been active.

The last verified command was already 10.628 ms old. In this [QNX 8.0 trace](evidence/timeline/FREEZE.txt), the total hold was 38.509 ms. Replaying the moving target against that fixed point showed a margin miss. SurgGate lets robotics engineers catch this kind of timing error before connecting hardware.

**[Take the 30-second RUN or HOLD challenge](https://prohle.github.io/surggate-rt/challenge.html)** · [Compare all nine trials](qnx/compare/README.md)

**[Try command leases and export a report](https://prohle.github.io/surggate-rt/lease-lab.html)** · [Math, failure records and reproduction](docs/leases.md)

## Matched freeze trials and separate Studio runs

The QNX supervisor enforces command leases in Studio and in a paired benchmark. It revokes simulated authority at the earlier of the heartbeat and geometric deadlines. Two fresh controllers replayed the same four commands. With the watchdog alone, permission ended at a command age of **42.847 ms**. Modeled clearance was at most **1.511 mm** just before withdrawal. With a lease, permission ended at **27.062 ms** and clearance stayed at least **2.353 mm** through simulated braking. This is a measured pair in QEMU. Two [live TCP runs](docs/live.md) also checked 636 commands each, including recovery after eight faults. The freeze withdrawals came at 26.286 and 26.360 ms of command age.

**Why not shorten the watchdog?** In two isolated QNX runs, a 20 ms timer kept resetting when pulses continued without new commands. At 40 ms the modeled clearance was at most 1.652 mm, below the required 2 mm. The lease withdrew at 26.960 and 26.973 ms. At a farther pose, the same short timer interrupted a stream that the lease allowed to renew. This test isolates expiry rules. Live Studio also has an input timeout.

**[Reconstruct the freeze](https://prohle.github.io/surggate-rt/hold-lab.html#timeline)** · [Compare 1,152 poses](https://prohle.github.io/surggate-rt/hold-lab.html#poses) · [Inspect the kernel trace](https://prohle.github.io/surggate-rt/trace-lab.html)

**[Download the offline decision lab](docs/hold-lab.html)** with GitHub’s **Download raw file** button and open it in a browser. Try the 35 ms challenge, inspect the fault timeline or choose **04 Pose explorer**. No SDK or web server is required.

[![Explore the 1,152 QNX requests and compare sphere and capsule decisions](docs/media/pose-explorer.png)](https://prohle.github.io/surggate-rt/hold-lab.html#poses)

**[From QEMU to a board](docs/hardware.md)** · We cross-compiled the controller and supervisor for 64-bit Arm with QNX SDP 8.0. Raspberry Pi 5 and NXP i.MX 8M Plus EVK are candidates for an isolated replay test. All runtime evidence comes from QEMU. Physical integration remains untested.

### Which command would you release?

Two optional QNX builds protect a fixed point across the whole simulated beat. A sphere leaves room for motion in every direction. A capsule uses the known line of travel. We sent the same 1,152 different requests to each guest, including an inflation request on every frame.

| QNX replay result | Sphere | Capsule |
|---|---:|---:|
| Commands held | 208 | 21 |
| Accepted points | 944 | 1,131 |
| Minimum full-cycle clearance bound | 2.134466 mm | 2.100958 mm |
| Mean correction on the 944 shared RUN requests | ≥ 3.437799 mm | ≤ 1.037462 mm |

The capsule reduced mean correction by **at least 69.82%** on that paired subset. It relies on a known target path. Both policies exceeded the simulated 2 mm requirement on their respective accepted points. [Inspect the method, held commands and limits](docs/pose-study.md). The points are individual commands, with no claim about travel between them.

[Watch the earlier captioned watchdog demo](docs/media/surggate-qnx.mp4) · [Run the codelab](docs/codelab.md) · [Inspect the kernel trace](evidence/qnx/trace.txt) · [Read the assumptions](docs/proof.md)

![Live QNX replay with the requested point inside the moving target, a corrected command and inflation blocked](docs/media/qnx-lab.png)

## Inspect a freeze without installing QNX

Download [trace-lab.html](docs/trace-lab.html) with GitHub’s **Download raw file** button and open it in a browser. The file works offline. Step through the recorded events, switch guest images and inspect the 20 individual freeze trials. The two instrumented traces are separate from those trials. To verify the embedded records, run `python3 evaluation/build_trace_viewer.py --check`.

## Try the failure experiment

With an activated QNX SDP 8.0, a prepared SSH-enabled x86_64 guest and Python 3.11+ on Ubuntu, run from this repository.

```sh
bash qnx/scripts/run-target.sh --studio
```

Studio applies [signal routing](qnx/studio-v2.patch) and [live lease enforcement](qnx/live/studio.patch) to its own build copy. A dedicated thread waits for the loop-stall request so it cannot asynchronously interrupt the resource manager. The original evidence builds are reproducible without `--studio`.

[Set up the image and toolchain](docs/codelab.md) first. The runner starts a disposable QEMU snapshot, builds with `qcc -Vgcc_ntox86_64`, deploys the binaries, verifies them, then serves [the dashboard](http://127.0.0.1:8790/). Keep the terminal open. Ctrl+C closes the snapshot. Run `QNX_LIVE=1 bash qnx/scripts/run-target.sh` for unattended live verification. Use `QNX_TRACE=1 bash qnx/scripts/run-target.sh --archive-studio` for the earlier trace exercise.

Choose **Introduce drift**, **Request inflation** and **2× replay**. The orange point shows the request. The green point is reconstructed from the output joints. Compare clearances and check that inflation is blocked on correction. The main dashboard needs no external assets. The optional [3D view](http://127.0.0.1:8790/anatomy) loads third-party browser libraries over the internet.

| Experiment from RUN | What the supervisor observes | What to verify |
|---|---|---|
| Pause input | Control loop pulses continue, fresh commands stop | INPUT_TIMEOUT or earlier geometric expiry, same PID |
| Freeze process | SIGSTOP suspends all controller threads | Watchdog trip, ESTOP, replacement PID |
| Stall loop | Main loop pauses while other threads can still run | Same watchdog response |
| Crash in automated suite | Child exits after SIGKILL | ESTOP and replacement without waiting for lost pulses |

The dashboard pauses the stream after an injected fault so you can inspect the independent supervisor. Choose **Resume input**. The first two qualifying commands stay in ESTOP. The third can authorize RUN. If telemetry is unavailable the lab clears the command display. A disconnected browser cannot establish the actuator state.

## What ran on QNX

The [clean checkout](evidence/qnx/revision.txt) at `18e7769` ran on QNX 8.0.0 x86_64 under QEMU. See the [qcc log](evidence/qnx/build.txt), [guest identity](evidence/qnx/uname.txt), [thread snapshot](evidence/qnx/guest.txt), [source and binary hashes](evidence/qnx/sha256.txt), [7 unit tests](evidence/qnx/tests.txt) and [16 live checks](evidence/qnx/edges.txt).

**10 of 10 freeze trials** started in RUN, observed ESTOP and a new PID, then recorded ESTOP → ESTOP → RUN. Injection to logged stop ranged from 21.002 to 31.652 ms with median 26.5865 ms. The [13 trial records](evidence/qnx/trials.jsonl) also include silence, crash and a loop stall. The [separate instrumented trial](evidence/qnx/trace-trial.txt) captures PID 864276 losing its heartbeat and PID 925716 rearming. Inspect the [decoded events](evidence/qnx/trace.txt) or [raw trace](evidence/qnx/trace.kev).

| QNX replay with prediction | Requests below margin | RUN below margin | Holds | Minimum sampled RUN clearance | Forecast RMS |
|---|---:|---:|---:|---:|---:|
| 1× | 915 / 3,000 | 0 / 2,998 | 2 | 3.750 mm | 0.203 mm |
| 2× | 960 / 3,000 | 0 / 2,998 | 2 | 3.493 mm | 0.178 mm |

[Prediction enabled](evidence/qnx/replay.json) and [prediction disabled](evidence/qnx/control.json) used the same two fixed poses and one repeating cycle. Both met the sampled margin. At 2×, prediction raised the minimum sampled clearance from 2.177 to 3.493 mm and reduced forecast RMS from 1.145 to 0.178 mm. At 1×, minimum clearance was unchanged. The [independent verifier](evaluation/verify_replay.py) uses synthetic timestamps and Python kinematics. The live dashboard instead runs a scripted drift policy. These experiments measure different behaviors.

A second run using a [newly built guest](evidence/qnx/fresh-image/) reproduced both replay reports byte for byte. All ten additional freezes recovered with a median of 27.70 ms. Run `python3 evaluation/check_evidence.py` to check source hashes, fault sequences, paired reports and trace ordering without a guest.

## Why QNX

- [Controller](qnx/src/surggate_rt.c) uses FIFO priority 62, ClockCycles and the /dev/surggate/arm resource manager. It corrects the requested tip, solves for joints and reruns forward kinematics before approval. Invalid or unverified inputs cannot authorize RUN. The control loop itself calls MsgSendPulse through report_progress, targeting 10 ms between pulses.
- [Supervisor](qnx/src/surggate_supervisor.c) runs a separate watchdog thread configured for FIFO 63. In [live Studio](qnx/live/authority.h), MsgReceive accepts synchronous offers, heartbeat pulses and a 1 ms requested timer. A heartbeat gap above 30 ms triggers a simulated stop and termination. The parent observes exit with waitpid and restarts via posix_spawn. In Studio only the supervisor grants RUN. The /dev/surggate/actuator resource manager accepts withdrawal from the controller.
- [Host](studio/server.py) generates a synthetic target from [ModularCirc](https://github.com/alan-turing-institute/ModularCirc) ventricular volume, sends private 106-byte TRANSFORM-like frames and queries the supervisor separately. The packing is project-specific. The planner uses hand-set rules. There is no learned image model.

## Limits that matter

[Review the conditional proof, fault tests and open validation requirements](docs/assurance.md). Run the host checks with the pinned solver before interpreting the recorded timing margins.

A separate [continuous clearance check](docs/proof.md#continuous-certificate-for-the-actual-returned-commands) covers all 11,992 RUN replies across two 6,000-frame QNX captures. For a fixed tip over 30 ms on the bundled simulated trajectory, the double-speed minimum improved by at least **1.315877 mm** with prediction. Both modes met the 2 mm requirement. Reproduce the bounds with `python3 evaluation/certify_commands.py --check`.

The 30 ms [held-point argument](docs/proof.md) applies only to the bundled motion model and a stationary command. The replay requests input expiry after 25 ms of local silence, checked around a 5 ms socket poll. Other test streams use 200 ms. Scheduling, blocking I/O and transport can extend observed intervals. The heartbeat threshold starts at the last pulse, while trial timing starts at injection. Two unplanned watchdog trips occurred during an earlier interactive QEMU rehearsal. Host load can interrupt a healthy guest.

This is a research simulator. It provides no physical brake, swept-path guarantee, clinical validation, certification or worst-case timing bound. Use only an isolated disposable guest. The demonstration control channel deliberately permits fault injection.

## Linux regression checks

```sh
make -C qnx linux
./qnx/build/linux/surggate_rt_linux 18945 &
controller=$!
trap 'kill "$controller" 2>/dev/null || true' EXIT
sleep 1
python3 -m unittest discover -s tests -v
python3 tests/test_edge_cases.py 18945
python3 evaluation/verify_replay.py 18945 Linux
python3 evaluation/verify_replay.py 18945 Linux --no-prediction
```

Use a free port 18945 and stop other controllers first. For a Linux preview after the tests, run `SURGGATE_EXPECT=Linux SURGGATE_QNX_PORT=18945 python3 studio/server.py`. The QNX watchdog controls require the guest.

[MIT license](LICENSE) · [ModularCirc notice](cardiac/ModularCirc-LICENSE) · [Submission text](SUBMISSION.md) · [Release plan](plan.md)

The current target record lives in [evidence/qnx](evidence/qnx/). Earlier Windows, Linux, benchmark, fault and 6fd6766 audit artifacts are historical comparisons.
