# Did the stream stop or did the robot controller freeze?

[Watch the 2:59 demo](https://www.youtube.com/watch?v=ucWoZ4atXrg) · [Devpost entry](https://devpost.com/software/surggate-rt)

[Try the command-age experiment](https://prohle.github.io/surggate-rt/) or [reproduce its two-pose comparison](../qnx/age/README.md). The tutorial below starts with the earlier watchdog experiments.

Build a two-process fault experiment on QNX 8.0. Use actuator state, heartbeat count and controller PID to distinguish lost input from lost control-loop progress. A freeze and a stalled loop can produce identical watchdog symptoms. Use independent thread or kernel events to tell them apart. Without that evidence, report **insufficient evidence**. No robot or patient data is involved.

[Earlier captioned watchdog walkthrough](media/surggate-qnx.mp4) · [Review the recorded answers](../evidence/qnx/trials.jsonl) · [Controller](../qnx/src/surggate_rt.c) · [Supervisor](../qnx/src/surggate_supervisor.c)

## Start with a 30-second decision

Open [RUN or HOLD](https://prohle.github.io/surggate-rt/challenge.html). At command age 30 ms, compare heartbeat age with its 20 ms limit and subtract the 8 ms reserve from the verified horizon. Choose a decision, switch to the repeat, then export the JSON. From the repository root run `python3 evaluation/build_challenge.py --verify ~/Downloads/surggate-comparison.json`. Read the [worked answer](../qnx/compare/README.md) and identify which timestamps are observation endpoints. With the guest configured, run `bash qnx/compare/run.sh` and pass its evidence directory to `python3 evaluation/compare.py`.

## When does a fresh heartbeat become insufficient?

[Open the lease lab](https://prohle.github.io/surggate-rt/lease-lab.html) and compare the two stops. Under **Inspect**, choose release case 2. Subtract the fourth acceptance timestamp from its expiry. Deduct 8 ms. Compare your deadline with the recorded revocation time. Which delay must you include when checking clearance? Inspect the 60 replies after rearm. Then open pilot case 8 and explain why the sphere withheld a recovery command.

Export the JSON. From the repository root check it with `python3 evaluation/leases.py --verify ~/Downloads/surggate-review.json`. With the prerequisites below, run `QNX_LEASE=1 bash qnx/scripts/run-target.sh` for a fresh campaign. Load its report through **Inspect → Connect a QNX capture**. This run uses a private QNX channel. Studio is a separate TCP experiment. [Check the worked answer, assumptions and recovery failures](leases.md).

## First decision in under a minute

[Open the lab in your browser](https://prohle.github.io/surggate-rt/hold-lab.html) or download [hold-lab.html](hold-lab.html) with **Download raw file** and open it locally. Select 35 ms at double speed and predict which configuration clears the 2 mm margin. Inspect the limiting command. Switch to 1× and repeat. Under **Fault timeline**, subtract acceptance from stop, then compare with injection to stop. Explain why one trial could miss the simulated margin even though the stop took less than 30 ms from injection.

The [worked solution and native build steps](decision-lab.md) show how to reproduce each observation. Install GNU patch for Studio and the additional experiments with `sudo apt-get install patch`. Studio also serves the lab at [/challenge](http://127.0.0.1:8790/challenge). The host reuses a single stream connection, displays the age of the cached reply and flags disagreement with the separately polled supervisor. Age is measured since host cache insertion. The supervisor owns the simulated actuator.

## Can you release more commands while keeping the margin?

Open **04 Pose explorer** at 0 mm insertion. Find frame 9. Change insertion and choose a cell marked ×. Compare a post-check failure with a rearming hold. Why are there more holds than failed checks? Look at the two frames following a rejection. Use the [worked comparison](pose-study.md) to reproduce both QNX builds, check the returned joints and explore assumptions. For this exercise, the guest command after setup is `QNX_CAPSULE=1 QNX_SWEEP=1 bash qnx/scripts/run-target.sh --archive-studio`.

## Start with a recorded freeze

Download [trace-lab.html](trace-lab.html) using **Download raw file** and open it locally. No SDK is needed for this exercise. Choose **Original image** and step from **Freeze** to **Trip** to **ESTOP**. Why is the time at ESTOP below 30 ms when the heartbeat gap exceeds 30 ms? Find the first frame from a different PID. Switch to **Fresh image** and check whether the same sequence holds. The ten bars under each trace are separate trials. Section 5 explains the timing difference.

## 1. Prepare a disposable guest

Use Ubuntu 24.04 or Ubuntu under WSL2 with an activated [QNX SDP 8.0](https://www.qnx.com/products/everywhere/) Linux installation. The tested variant is gcc_ntox86_64. Install Git, Python 3.11+, GNU make, QEMU x86 and the OpenSSH client. Use a local shell in the cloned repository. Keep ports 2222, 18944, 18950 and 8790 free. The SDK, VM and credentials stay on your machine.

```sh
sudo apt-get install git python3 make patch qemu-system-x86 openssh-client
export QNX_SDP_ENV="$HOME/qnx800/qnxsdp-env.sh"
source "$QNX_SDP_ENV"
command -v qcc mkqnximage traceprinter
make -C qnx qnx
```

Expect three qcc commands. If the SDK is elsewhere, change QNX_SDP_ENV. If you have no SSH key, create one with `ssh-keygen -t ed25519`. Keep the private key on the host. Load a passphrase-protected key into your SSH agent before the automated run.

Create a new image in a private directory. The subshell returns you to the repository. Only a public key is supplied to the image builder.

```sh
vm=$(mktemp -d "$HOME/surggate-vm-XXXXXXXX")
(
  cd "$vm" || exit 1
  mkqnximage --type=qemu --arch=x86_64 --ssh-ident="$HOME/.ssh/id_ed25519.pub" --sshd-pregen=yes --noprompt
)
export QNX_IMAGE="$vm/output/disk-qemu"
ssh-keygen -lf "$vm/local/misc_files/ssh_host_ed25519_key.pub"
```

If you already have a suitable guest, set QNX_IMAGE to its absolute disk path instead. Default is ~/qnx800-vm/output/disk-qemu. The runner pins the matching generated Ed25519 public host key when present. Set QNX_HOST_PUBKEY for a separately stored public key. Otherwise verify the SSH prompt against your guest console. Never publish the image or its private keys.

## 2. Boot, build and collect evidence

```sh
bash qnx/scripts/run-target.sh --studio
```

Studio applies [signal routing](../qnx/studio-v2.patch) and [live leases](live.md) to its own build copy. A dedicated thread waits for the loop-stall request so it cannot asynchronously interrupt the resource manager. The original evidence builds are reproducible without `--studio`.

Wait for the evidence directory and local Studio URL. This runs the destructive fault experiments **only inside a disposable snapshot**. The three forwarded guest ports bind to loopback. Do not expose them to a network. The host sends private test frames to port 18944 and supervisory commands to 18950. The preflight checks that the guest has no existing SurgGate devices.

Open [Replay lab](http://127.0.0.1:8790/). In a second host terminal, inspect the generated files from the repository root.

```sh
out=$(ls -td evidence/target-* | head -1)
cat "$out/uname.txt" "$out/guest.txt"
cat "$out/live-report.json"
python3 evaluation/check_live.py "$out"
sha256sum -c "$out/sha256.txt"
```

Expect QNX 8.0.0, a controller thread at 62f and supervisor threads at 63f. The fixed-width pidin name field can truncate the beginning of the supervisor name. QNX can change effective thread priorities during IPC. Check individual rows, not a single label for the whole process.

## 3. Separate command validity from process health

Start with RUN visible. Choose **Introduce drift**, **Request inflation** and **2× replay**. The orange command approaches the target. Look for a nonzero correction and zero inflation on corrected frames. The yellow-orange and green values are 3D distances to the current target surface. The picture is an X–Z projection. The plotted line is schematic.

Run `python3 evaluation/certify_commands.py --check` offline with Python 3.11+. Find the two double-speed minimum intervals. Subtract the upper control endpoint from the lower prediction endpoint. You should obtain a guaranteed improvement of 1.315877 mm for the fixed-tip model. Run `python3 evaluation/certify_commands.py evidence/commands/repeat --check` to compare the second capture. The log hashes change while the bounds agree.

Even a valid corrected point cannot establish safety along the path between points. Read the [30 ms argument](proof.md) for the assumptions. Read [the paired replay results](../README.md#what-ran-on-qnx) to see which metric changes when prediction is disabled.

## 4. Compare three known injections

Read the controller PID reported by the supervisor and pulse count before each action. Wait for RUN before the next experiment.

1. Choose **Pause input**. Look for ESTOP from INPUT_TIMEOUT or an earlier LEASE_EXPIRED. The PID stays fixed. Pulse counts advance because the control loop still polls for work. Choose **Resume input** and look for ESTOP → ESTOP → RUN.
2. Choose **Freeze process**. SIGSTOP suspends the entire controller. Check the previous withdrawal reason and sequence. The lease can expire before the heartbeat timeout terminates the child and starts a replacement. Look for an incremented trip count and changed PID. PROCESS_EXIT can replace WATCHDOG_PULSE_TIMEOUT after termination. The dashboard keeps input paused for inspection. Resume it.
3. Choose **Stall loop**. A demo signal asks only the command loop to pause. The resource manager thread can still run. Because report_progress belongs to the command loop, pulses cease. Confirm another trip and new PID. Resume input.

In the [fault timeline](https://prohle.github.io/surggate-rt/hold-lab.html#timeline), four SG_PROBE markers during a loop stall show another thread ran in that process. A gap in markers alone cannot establish a freeze. The known SIGSTOP injection identifies the recorded freeze. Studio reads the versioned geometry from the controller reply. Unknown policies suppress the motion overlay.

### Repeat the recovery test on the Studio build

Run these separately with Studio closed. The first uses the archived heartbeat-only Studio build without the browser. The second records independent kernel events on a separate instrumented build.

```bash
QNX_STUDIO=1 QNX_SOAK=replay-v1 bash qnx/scripts/run-target.sh
QNX_TIMELINE=1 bash qnx/scripts/run-target.sh
```

The [soak](../evaluation/soak.py) repeats silence, kill, stall and freeze three times each. Every recovery must pass the original watchdog checks and then return 500 consecutive RUN replies at a requested 100 Hz, with the expected guest policy, continuous frame counts, unchanged PID and no extra watchdog trip. Each attempt writes its own evidence directory, including partial results on failure. A finite run cannot prove future reliability.

For direct inspection while Studio is running, use the QEMU serial shell in the manual workflow below, or a verified SSH session to root@127.0.0.1 on port 2222. Run these commands inside QNX.

```sh
uname -a
cat /dev/surggate/actuator
cat /dev/surggate/arm
pidin -F '%a %b %p %J %N' | grep -E 'surggate_rt|urggate_supervisor'
```

The arm device belongs to the replaceable process. During a freeze, inspect the independent actuator first. A failed connection alone cannot tell you whether the actuator stopped.

## 5. Reconstruct the sequence from kernel events

The automated trace covers a separate freeze after both replay passes. The recorded case is [here](../evidence/qnx/trace.txt). Decode your own file on the host after sourcing the SDK in the second terminal.

```sh
traceprinter -f "$out/trace.kev" | grep -E 'SURGGATE_RUN|FAULT_INJECT|WD_TRIP|ACTUATOR_STATE|RESPAWN' | cut -d '"' -f 2
```

Find the RUN event before injection and compare its PID with the last RUN event. Subtract the injection mono_ms from the watchdog ESTOP mono_ms. In the [published trial](../evidence/qnx/trace-trial.txt), 33695.569 − 33666.196 gives 29.373 ms. The reported heartbeat gap is 33.53 ms. Explain the difference before reading on.

The last pulse preceded the injection. The threshold measures silence since that pulse. The timer checks every 5 ms, and scheduling adds variability. Neither the observed intervals nor the test's 60 ms acceptance check is a guaranteed deadline.

## 6. Finish and troubleshoot

Press Ctrl+C in the runner terminal. The guest snapshot is discarded and evidence stays on the host. For unattended live verification use `QNX_LIVE=1 bash qnx/scripts/run-target.sh`. For the archived kernel trace use `QNX_TRACE=1 bash qnx/scripts/run-target.sh --archive-studio` on an instrumented guest.

- If the guest exits, check the printed console log and free the loopback ports. If SSH faults on startup, use the default QEMU CPU configuration in [qemu_run.sh](../qnx/scripts/qemu_run.sh). On the tested host, plain max caused an sshd memory fault. The launcher disables SHA-NI, AVX2 and AES exposure. QNX_CPU overrides this choice.
- For manual diagnosis run `bash qnx/scripts/qemu_run.sh "$QNX_IMAGE" -snapshot -monitor none` in one terminal. In another, export the same image path and run `bash qnx/scripts/verify.sh`. Use a fresh guest each time. If SSH has crashed, the disposable serial shell workaround tested on the original image is `OPENSSL_ia32cap=0:0 /system/bin/sshd -f /system/etc/ssh/sshd_config`. Verify the image key and root login before deployment.
- If faults occur without injection, compare the monotonic event times and guest load. Keep the failed log. Avoid concurrent Studio sessions or other traffic during verification. Run the same experiment again under lighter load and report the difference.
- To extend the exercise, predict which of the four modes in [the test](../tests/watchdog.py) changes the PID without incrementing the watchdog count. Check KILL in trials.jsonl. The parent learns about process exit through waitpid.
