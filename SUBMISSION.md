# SurgGate-RT | A 27.881 ms stop left a command held for 38.509 ms

**Robotics & Medical** · QNX 8.0 x86_64 on QEMU · QNX SDP 8.0 · qcc gcc_ntox86_64

## Would you release this command?

A simulated catheter controller freezes. The watchdog stops the actuator within 30 ms of injection. Did the last accepted tip position keep its 2 mm clearance?

The [QNX trace](https://github.com/prohle/surggate-rt/blob/main/evidence/timeline/FREEZE.txt) gives us three timestamps on one guest clock. The command was already **10.628 ms old** when we froze the process. Add **27.881 ms** until the stop and the point was held for **38.509 ms**. At twice the modeled speed, the [independent reconstruction](https://github.com/prohle/surggate-rt/blob/main/evaluation/check_timeline.py) shows clearance was **at most 1.748157 mm** one microsecond before that stop. The 30 ms calculation ended too soon.

[Open the fault timeline](https://prohle.github.io/surggate-rt/hold-lab.html#timeline) and compare the two elapsed times on the same event. Then try [Pose explorer](https://prohle.github.io/surggate-rt/hold-lab.html#poses), insertion 0 mm, frame 9. Would you hold or release it? The [lab homepage](https://prohle.github.io/surggate-rt/) also offers both experiments as offline downloads.

## Who stopped and rearmed the actuator?

Only progress through the [QNX control loop](https://github.com/prohle/surggate-rt/blob/main/qnx/src/surggate_rt.c) renews the heartbeat with MsgSendPulse. The [supervisor](https://github.com/prohle/surggate-rt/blob/main/qnx/src/surggate_supervisor.c) receives pulses, owns the simulated actuator, sets ESTOP and starts a replacement. In the recorded freeze, PID 815128 was replaced by 892951. Two commands were held. The third verified command restored RUN. The [recovery check](https://github.com/prohle/surggate-rt/blob/main/evaluation/check_timeline.py) requires another 60 RUN replies over at least half a second with no additional trip.

A watchdog trip alone cannot distinguish a process freeze from a loop stall. We use separate probe and kernel events. An [earlier interrupted run](https://github.com/prohle/surggate-rt/tree/main/evidence/timeline/interrupted) shows why the first RUN reply alone is a weak recovery test.

## How we checked the answer

The independent [checker](https://github.com/prohle/surggate-rt/blob/main/evaluation/check_sweep.py) reconstructs the tip from the returned joint commands. It tests clearance against the modeled motion between samples. That lets robotics engineers examine a proposed command even if the controller reports success.

We asked how to keep the margin for an entire beat without steering unnecessarily far from the operator’s request. Our first design reserves a sphere for motion in every direction. The second builds a capsule around the known path of the simulated target.

We sent [1,152 different poses](https://github.com/prohle/surggate-rt/blob/main/docs/pose-study.md) to each QNX build in identical order. The sphere held 208 requests. The capsule held 21. On the 944 requests both accepted, the capsule reduced mean tip correction by at least **69.82%**. An independent checker reconstructed the tips from the returned joints and bounded clearance across the whole simulated beat. Both designs exceeded the 2 mm requirement on every accepted point. The capsule depends on the target staying on the modeled path.

## What engineers can verify

SurgGate-RT is a fault lab for robot control software. It checks whether the last verified command stays within a simulated clearance envelope during a stall and records who stops and rearms the actuator. The case uses a synthetic target driven by ModularCirc ventricular volume. The calculation assumes a fixed tip and a specific trajectory. We have no physical, clinical or user-time validation.

[Reproduce the experiment on QNX](https://github.com/prohle/surggate-rt/blob/main/docs/codelab.md) · [Inspect the trace](https://prohle.github.io/surggate-rt/trace-lab.html) · [Source](https://github.com/prohle/surggate-rt)
