# SurgGate-RT judging audit • December 14, 2026

**Best fit** is Robotics & Medical and the QNX-specific technology bonus. Pitch a regression lab for robotics developers who need to distinguish invalid commands, missing input and a frozen controller before connecting hardware. QEMU is eligible. The [rules](https://qnx.devpost.com/rules) give all four criteria equal weight and use implementation first for ties.

## Release blockers

1. GitHub reported PRIVATE with MIT detected. Anonymous access returned 404. Remote main was 0efdfc3, the only branch. The local evidence-lab branch in C:/workspace/SurgGate contains two more commits, ending at 6fd6766. The separate main workspace has uncommitted edits. Preserve those separately. Publish the reviewed and tested revision plus evidence, then confirm anonymous access and the visible license.
2. The repository contains a Windows recording and a plan. A public YouTube URL and completed submission could not be verified. Show actual QNX output in under three minutes. Confirm entrant eligibility, select Robotics & Medical and enter a codelab URL in its field if competing. Deadline is December 15 at 2 pm EST.
3. On 6fd6766, README.md, SUBMISSION.md and studio/lab.html still lead with Windows evidence. Include readable QNX build, guest, test and replay results from target-3RxSCxfy plus this audit. Keep historical results clearly separate. The last remote CI success covered the older revision.

## Review findings and repairs

- **Implementation.** tests/test_edge_cases.py lines 137–175 establish ESTOP immediately before FREEZE. That run shows watchdog action and restart but does not demonstrate a RUN-to-ESTOP transition. Require RUN before injection, observe ESTOP, changed PID and the first three responses. The standalone check here did so ten times. The 30 ms threshold is measured from the last heartbeat. The test accepts up to 60 ms from injection. Neither is a guaranteed response deadline.
- **Fault coverage.** qnx/src/surggate_rt.c lines 206–261 send pulses from a separate thread and check input expiry in the socket loop. A stalled control thread can leave pulses alive. Limit the claim to process suspension and input silence. A future test should pause only the control loop and track its progress independently. The 30 ms geometric horizon expires before the 200 ms input timeout. docs/proof.md properly limits the argument to a stationary command and specified replay.
- **Design.** studio/server.py lines 165–187 derive the off view from the same request. studio/heart.html labels it Fixture OFF and uses AI and QP-CBF terminology. Show requested versus corrected commands, label the scripted planner, and use /lab for the live comparison. Display supervisor state separately from controller telemetry so a disconnected controller alone cannot imply a verified stop.
- **Impact.** Show how an engineer diagnoses a lost stream with unchanged PID versus a process freeze with a new PID. A simulated command margin is distinct from measured catheter travel. No physical tracking, patient outcome or hardware timing claim follows.
- **Innovation.** evaluation/verify_replay.py alternates two fixed commands against one repeated cycle at two rates. It does not exercise the Studio planner. qnx/src/surggate_rt.c applies the 3.63 mm allowance even with prediction disabled. The Linux comparison found zero RUN margin misses in both conditions. At 2×, prediction improved the lowest sampled clearance from 2.177 to 3.493 mm. At 1× both were 3.750 mm. Show this control and distinguish forecast accuracy from constraint enforcement.
- **Codelab.** The default guest repeatedly faulted at sshd startup. Document the tested recovery below, remove the author-specific WSL username and include a working mkqnximage recipe. Capture effective priorities for both processes. The saved pidin threads output lacks a priority column. The device labels alone do not verify scheduling.

## Evidence and reproduction

The fresh QNX 8.0 x86_64 QEMU snapshot used the existing binaries verified against target-3RxSCxfy/sha256.txt. The SDK, keys and disk are excluded. Boot with qnx/scripts/qemu_run.sh and pass the image path followed by -snapshot. On this disposable image only, after sshd crashed, restart from the serial console with the following command.

    OPENSSL_ia32cap=0:0 /system/bin/sshd -f /system/etc/ssh/sshd_config

Verify the SSH host key and deploy the two binaries as in qnx/scripts/verify.sh. Start a fresh supervisor with the controller on 18944 and status on 18950. Leave Studio off. From the 6fd6766 repository root run python3 /path/to/check.py. It deliberately freezes the disposable guest controller ten times. See trials.jsonl and guest.txt. The guest was terminated after collection.

All 10 trials passed. Supervisor injection-to-ESTOP timestamps ranged from 25.998 to 37.864 ms with median 28.748 ms. Three exceeded 30 ms. The sampled reason may advance to PROCESS_EXIT after a watchdog trip. The guest log records ten watchdog timeouts. Recovery includes a deliberate 220 ms host wait, so do not present it as minimum restart latency.

For the separate Linux control run make -C qnx linux then python3 /path/to/compare.py in a clean 6fd6766 checkout. See linux.jsonl. The 6,000-frame replay uses synthetic time. The different OS comparison is a functional check only.

## Suggested 2 minute 40 second recording

- 0–20 s. Show a command entering the moving zone and inflation being withheld.
- 20–45 s. Show uname, the supervisor, controller and live QNX device reads.
- 45–100 s. Stop input, then restore it. Freeze from confirmed RUN. Keep the independent supervisor visible through the PID change and three re-verification frames.
- 100–140 s. Show the QNX replay counts, four holds and observed watchdog range. Label the Linux prediction control separately.
- 140–160 s. Explain the held-point limitation, show the reproduction path and repository URL.
