# SurgGate-RT | When the controller freezes

**Robotics & Medical** · QNX 8.0 x86_64 on QEMU · QNX SDP 8.0 · qcc gcc_ntox86_64

## What inspired us

A robot that stops responding can leave an engineer guessing. Did the input stream disappear? Did the process crash? Or is the process still alive with its control loop stuck? A dashboard attached only to that process goes quiet in all three cases.

SurgGate-RT gives robotics developers a repeatable way to tell those failures apart before they connect hardware. We chose a simulated catheter and a moving target because a command that looks acceptable now can lose clearance as the target moves.

## The experiment that changed our design

A [QNX trace](https://github.com/prohle/surggate-rt/blob/main/evidence/timeline/FREEZE.txt) showed a 27.881 ms response to a process freeze. That looked quick enough for our 30 ms geometric calculation until we measured from the last accepted command. It was already 10.628 ms old at injection. At 38.509 ms, holding that point while the simulated target kept moving missed our 2 mm margin.

We added a [whole-cycle option](https://github.com/prohle/surggate-rt/blob/main/docs/decision-lab.md). With the watchdog unchanged, it reserves enough space for the entire motion of the bundled beat. We replayed the same request streams and independently checked 11,992 accepted points against every phase. The minimum was at least 2.094718 mm. At double speed with prediction on, the average correction grew from 2.382 to 3.375 mm.

A robotics team can use this lab before hardware integration to decide how much deviation from a requested path is acceptable when commands stop arriving. [Download the offline decision lab](https://github.com/prohle/surggate-rt/blob/main/docs/hold-lab.html) and try the 35 ms challenge. The longer replay and short fault trial have different input histories. A pass on one sequence cannot predict the next.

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

## Try it

[Build and run the QNX fault lab](https://github.com/prohle/surggate-rt/blob/main/docs/codelab.md) · [Repository](https://github.com/prohle/surggate-rt)
