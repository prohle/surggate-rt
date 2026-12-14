# When should permission to move expire?

[Open the command lab](https://prohle.github.io/surggate-rt/lease-lab.html) · [Release events](../evidence/leases/release/events.txt) · [Pilot events](../evidence/leases/pilot/events.txt) · [Protocol](lease-protocol.md)

SurgGate is a pre-deployment test for robot control software. It answers a narrow question. If a controller freezes, does its last authorized point stay clear of a moving target until the independent supervisor withdraws permission? This experiment simulates the actuator and uses an assumed braking interval. The answer cannot authorize a real device.

## Two experiments, one guest clock per trial

The [original Studio-family trace](decision-lab.md) showed a 27.881 ms injection-to-stop response. The accepted command was already 10.628 ms old. At 38.509 ms the point failed the modeled margin. That observation motivated the new experiment. All timestamps within a trial use the same QNX guest monotonic clock.

The [lease fixture](../qnx/lease/fixture.py) takes the four returned joint vectors from that recording, ending at frame 67 and model phase 6. The new controller submits them as commands 1–4 in two fresh processes. The QNX guest uses the same solver, message layout, requested injection offset of 11 ms, 30 ms progress window and 1 ms timer interval in both arms. The fixed arm computes the geometric bound for comparison and ignores it for expiration. Both report the actual time the simulated authority flag changed.

| Guest result | Heartbeat only | Heartbeat + lease |
|---|---:|---:|
| PID | 720920 | 753687 |
| Age at SIGSTOP request | 11.926 ms | 11.228 ms |
| Authority deadline after acceptance | 41.926 ms | 26.000 ms |
| Observed revocation age | 42.847 ms | 27.062 ms |
| Reaction beyond deadline | 0.921 ms | 1.062 ms |
| Clearance evidence | ≤ 1.510532 mm just before revocation | ≥ 2.353510 mm through simulated stopping |
| Test decision | HOLD | RELEASE for this scenario |

The observed ages differ by 15.785 ms. The offsets differ by 0.698 ms. This is a matched input demonstration with scheduling variation, not an estimate of typical improvement. The first bound is a witness at a single instant. The second is a lower bound over an interval. Subtracting them would not measure an exact clearance gain.

## Authority and fault handling

The [controller](../qnx/lease/controller.c) runs at FIFO 62. The [supervisor](../qnx/lease/supervisor.c) runs at FIFO 63. It creates a QNX channel and a monotonic kernel timer, spawns a child and serializes synchronous MsgSend offers, progress messages, disconnect pulses and timer pulses in MsgReceive. The child's timestamp is taken after its geometric calculation, immediately before sending. The receive timestamp is recorded separately. The lease clock includes IPC time. Earlier sensing and computation latency are outside this replay.

Each channel has one controller owner. Its kernel sender PID, connection, version, strict next sequence, increasing timestamp, joint limits, model center and horizon must check out. A new PID gets a new channel and starts at 1. The first two valid offers are held. The third can authorize RUN. A progress message for the current sequence renews only the heartbeat deadline. Expiration is checked before applying new messages. A late renewal cannot resurrect an expired offer.

```text
valid_until = accepted + independently recomputed horizon
deadline = min(last_progress + 30000, valid_until - 5000 - 3000)  [µs]
```

The 5 ms reaction budget covers detection and software scheduling. Another 3 ms represents assumed actuator stopping. In the matched example the 34 ms horizon leaves a 26 ms authority deadline. The flag actually went low at 27.062 ms. Code cannot force a descheduled process to execute at the deadline. The verifier rejects revocations more than 5 ms late and checks the stop plus 3 ms against the model. A new channel and replacement PID after each case are deliberate test resets, including after input silence. The ordinary Studio controller may retain its PID on silence.

The paired benchmark uses a dedicated scripted source. [Live Studio](live.md) now uses the same horizon checker in its TCP route and records grants and withdrawals separately. It reuses the continuum solver and runs all three policies in one controller binary. It does not silently retrofit the previous Studio TCP recordings. The legacy Studio resource manager separately checks the active writer PID and reads policy telemetry from the guest. A lease trial uses private channel messages instead of the Studio device path. No hardware command is sent.

## What the math covers

[geometry.h](../qnx/lease/geometry.h) reconstructs the point from the joint vector independently in each process. The two processes share that C implementation. The independent [Python verifier](../evaluation/leases.py) uses [outward interval arithmetic](proof.md), the logged decimal joints and exact rational volume interpolation. It does not trust reported tip coordinates.

The synthetic center is (−11, 0, 10) + u (−0.8, 0, 0.6) mm. The axis has unit length. Project the reconstructed tip onto that axis and clamp the projection to the interval of reachable u. Its distance to the nearest such center must be at least 4 mm radius + 2 mm margin + 0.01 mm uncertainty. The triangle inequality accounts for any displacement bounded by that uncertainty. C adds 0.000001 mm of numerical slack.

- **heart-v1** advances the bundled volume curve from the given phase at 1× or 2×. Volume is linear between 10 ms knots and its radius transform is monotone. All knot times align with the 1 ms scan, so the running extrema cover intervening positions.
- **linear-v1** encloses every trajectory on the same axis within 40 mm/s times the selected rate from the supplied starting point. It checks the entire expanding interval, including reversals and speeds unseen at acceptance. This provider does not model unrestricted 3D motion.
- **replay-v1** submits the archived command. **sphere-v1** projects to an 11.70 mm center distance. **capsule-v1** projects away from the whole path and requires at least 6.10 mm after inverse kinematics. Both whole-path policies are limited to the pinned heart model. They also receive finite leases.

The horizon is the last verified whole millisecond, capped at 60 ms. It is not the exact first unsafe instant. The C check denies unverifiable offers or horizons no longer than the reserve. The verifier independently checks every logged horizon, including the next millisecond for uncapped offers, and includes an additional microsecond in its post-stop interval. A newly observed off-model center is rejected. Unobserved trajectory changes after a freeze remain an assumption.

## Reproduce or attach to a test ticket

For the standalone files use **Download raw file** on [lease-lab.html](lease-lab.html). Open it locally. Choose **Inspect** and review command 4, the rejection reason, PID change and all recovery replies. **Export report** includes both campaigns, source and input hashes, policy versions, joint commands, acceptance and expiration times, failed checks, assumptions and any exercise answers.

From the repository root on Linux with Python 3.11 or later and GCC, run the following checks. The last line needs the downloaded report.

```bash
python3 evaluation/leases.py --check
python3 evaluation/test_lease.py
bash qnx/lease/check-host.sh
python3 evaluation/leases.py --verify ~/Downloads/surggate-review.json
```

For a new run use the [codelab prerequisites](codelab.md) and QNX SDP 8.0 with an SSH-enabled x86-64 QEMU image. The runner prints its unique evidence directory and shuts down the guest. The second command can rebuild the report using that directory.

```bash
QNX_LEASE=1 bash qnx/scripts/run-target.sh
python3 evaluation/leases.py --run evidence/target-XXXXXXXX > report.json
```

Import that JSON under **Inspect → Connect a QNX capture**. The browser displays local files as supplied. Verify them on the host against their original raw events. The export verifier compares the bundled evidence against the checkout. It cannot authenticate the origin of an arbitrary guest or judge a participant's explanation.

The build selects QNX qcc gcc_ntox86_64. Use `ARCH=aarch64le bash qnx/lease/build.sh /tmp/sg-arm` for a cross-build. The guest runs `./sg lease replay heart 2 freeze 11000 0` for the primary lease arm. The positional arguments specify authority mode, policy, provider, rate, fault, requested delay in µs and load flag. See [the exact ordered campaign](../evidence/leases/release/cases.txt). Guest telemetry reports the selected versions. All commands refer to the simulated bench only.

## Retained failures and limits

The [pilot](../evidence/leases/pilot/) used straight recovery joints. Three sphere cases refused that pose as the target moved. The release requests a 30° retreat and keeps the same safety limits. Pilot cases without an explicit denial record have incomplete evidence. The [release](../evidence/leases/release/) completed 20 recoveries, each with two holds, RUN and 60 more RUN replies over at least 500 ms. The fixed run is an intentional negative control. In case 20 expiry preempted the requested freeze. It is evidence of expiry, not another observed freeze. Loaded cases add one runnable FIFO 10 guest task. The first 18 cases include idle and loaded faults. There is no claim of independence or reliability probability.

The [separate Studio soak](../evidence/leases/studio/) recorded 12 recoveries and 6,000 continued RUN replies. An outside writer failed to change the simulated actuator. The [prior extra watchdog trip](https://github.com/prohle/surggate-rt/tree/0e8f1d5119635488857cabbe1abd3d7ef01e81db/evidence/release-8c836e5) followed a 33.157 ms pulse gap. An older [exit code 2](../evidence/timeline/interrupted/early-exit/) lacks site-specific diagnostics. Those historical causes remain unresolved. The paired benchmark removes TCP from the lease decision, records child exit status and distinguishes IPC disconnects, expiry and rejected offers. Historical TCP disconnects cannot be diagnosed uniquely from a failed read.

Time-limited rights have a long history, including [Gray and Cheriton's work on leases](https://www.cs.cmu.edu/afs/cs.cmu.edu/academic/class/15712-s12/www/papers/gray89.pdf). SurgGate combines a geometry-derived interval with QNX process isolation, channel identity, timer pulses and replayable decisions. No worldwide novelty or operating-system superiority is claimed.

The [human-study protocol](lease-protocol.md) and blind exercise are available. Browser exercises use synthetic vignettes, not study results. A physical board, independent output measurement, consented engineer study and external-controller replication remain unverified.

## Independent checkout repeat

An anonymous GitHub clone at [8950aaa](https://github.com/prohle/surggate-rt/tree/8950aaa) reproduced all 20 checks with the [same lease executable hash](../evidence/leases/repeat/inputs.txt). In this [repeat](../evidence/leases/repeat/events.txt) the fixed and leased revocation ages were 42.061 ms and 26.106 ms. The leased lower bound through simulated stopping was 2.442547 mm. Choose **Clean-clone repeat** in the report. The primary figures in the video remain the first revised campaign.

The writer check was recorded before the Studio patch was renamed. The original version is preserved as `qnx/studio.patch` for historical recordings. The bytes used for the authorized build are now in `qnx/studio-v2.patch`. The [reconstruction test](../evaluation/test_lease.py) checks the recorded patch hash and both resulting C files.
