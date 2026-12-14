# SurgGate-RT | A 27.881 ms stop left a command held for 38.509 ms

**Robotics & Medical** · QNX 8.0 x86_64 on QEMU · QNX SDP 8.0 · qcc gcc_ntox86_64

## Would you release this command?

A simulated catheter controller freezes. The watchdog stops the actuator within 30 ms of injection. Did the last accepted tip position keep its 2 mm clearance?

The [QNX trace](https://github.com/prohle/surggate-rt/blob/main/evidence/timeline/FREEZE.txt) gives us three timestamps on one guest clock. The command was already **10.628 ms old** when we froze the process. Add **27.881 ms** until the stop and the point was held for **38.509 ms**. At twice the modeled speed, the [independent reconstruction](https://github.com/prohle/surggate-rt/blob/main/evaluation/check_timeline.py) shows clearance was **at most 1.748157 mm** one microsecond before that stop. The 30 ms calculation ended too soon.

[Open the fault timeline](https://prohle.github.io/surggate-rt/hold-lab.html#timeline) and compare the two elapsed times on the same event. Then try [Pose explorer](https://prohle.github.io/surggate-rt/hold-lab.html#poses), insertion 0 mm, frame 9. Would you hold or release it? The [lab homepage](https://prohle.github.io/surggate-rt/) also offers both experiments as offline downloads.

## How we checked the answer

The independent [checker](https://github.com/prohle/surggate-rt/blob/main/evaluation/check_sweep.py) reconstructs the tip from the returned joint commands. It tests clearance against the modeled motion between samples. That lets robotics engineers examine a proposed command even if the controller reports success.

We asked how to keep the margin for an entire beat without steering unnecessarily far from the operator’s request. Our first design reserves a sphere for motion in every direction. The second builds a capsule around the known path of the simulated target.

We sent [1,152 different poses](https://github.com/prohle/surggate-rt/blob/main/docs/pose-study.md) to each QNX build in identical order. The sphere held 208 requests. The capsule held 21. On the 944 requests both accepted, the capsule reduced mean tip correction by at least **69.82%**. An independent checker reconstructed the tips from the returned joints and bounded clearance across the whole simulated beat. Both designs exceeded the 2 mm requirement on every accepted point. The capsule depends on the target staying on the modeled path.

For engineers testing a new controller, this is a concrete choice between a more general motion allowance and a tighter path assumption. [Download the offline decision lab](https://github.com/prohle/surggate-rt/blob/main/docs/hold-lab.html), select Pose explorer and inspect frame 9. You can see which commands failed the geometry check and which were held while the controller rearmed.

## What it does

A scripted planner drifts toward a synthetic exclusion zone driven by ventricular volume from the open-source ModularCirc Naghavi model. The QNX controller checks measured and forecast positions, corrects the requested point, solves for catheter joints and reconstructs the tip before accepting it. Correction inhibits simulated balloon inflation.

Pause input and the controller remains alive. Freeze the process or stall its command loop and a separate supervisor stops the simulated actuator and restarts the controller. Watch the PID change. Two qualifying commands are held. The third can restore RUN.

## Why QNX

We originally sent heartbeats from a separate thread. That thread could keep reporting a healthy process while the control loop was stuck. Now only progress through the QNX control loop generates a pulse.

[The controller](https://github.com/prohle/surggate-rt/blob/main/qnx/src/surggate_rt.c) calls MsgSendPulse in report_progress and publishes /dev/surggate/arm. [The supervisor](https://github.com/prohle/surggate-rt/blob/main/qnx/src/surggate_supervisor.c) combines MsgReceivePulse with a kernel timer in pulse_watchdog_thread. It owns /dev/surggate/actuator and uses posix_spawn to replace the child. Its status channel remains available when the controller cannot reply.

## What we measured

All ten [process freezes](https://github.com/prohle/surggate-rt/blob/main/evidence/qnx/trials.jsonl) began in RUN, reached ESTOP and recovered under a new PID. Median injection-to-stop time was 26.59 ms, with a range of 21.00–31.65 ms. A [decoded QNX kernel trace](https://github.com/prohle/surggate-rt/blob/main/evidence/qnx/trace.txt) follows a separate freeze across two PIDs.

In a [6,000-frame replay](https://github.com/prohle/surggate-rt/blob/main/evidence/qnx/replay.json), 1,875 requests missed the simulated margin. An independent Python checker found zero sampled margin misses among 5,996 accepted commands. Four frames were held. With prediction disabled, the geometric allowance still met the margin. At double speed, prediction increased the minimum sampled clearance from 2.177 to 3.493 mm.

A separate [continuous clearance check](https://github.com/prohle/surggate-rt/blob/main/docs/proof.md#continuous-certificate-for-the-actual-returned-commands) covers all 11,992 RUN replies across two 6,000-frame QNX captures. For a fixed tip over 30 ms on the bundled simulated trajectory, the double-speed minimum improved by at least **1.315877 mm** with prediction. Both modes met the 2 mm requirement. Reproduce the bounds with `python3 evaluation/certify_commands.py --check`.

These measurements cover one repeated synthetic cycle and a simulated actuator. The 30 ms argument covers a held command under stated assumptions. Host scheduling can cause extra watchdog trips. QEMU results establish neither a timing guarantee nor clinical safety.

A further test caught an unexpected watchdog stop shortly after recovery. Our instrumented check now requires another 60 RUN replies over at least half a second, with the same replacement PID and no extra trips. A separate observation thread continued to emit trace markers when only the command loop stalled. Faults, including unsuccessful attempts, are documented in the decision lab methods.

## From simulation to the bench

We [cross-compiled both processes for Arm64](https://github.com/prohle/surggate-rt/blob/main/docs/hardware.md). Runtime evidence comes from QEMU. No board or robot has been tested.

## Try it

[Build and run the QNX fault lab](https://github.com/prohle/surggate-rt/blob/main/docs/codelab.md) · [Repository](https://github.com/prohle/surggate-rt)
