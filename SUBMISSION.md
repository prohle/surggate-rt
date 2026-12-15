# SurgGate-RT | How long can a robot hold its last command?

**Robotics & Medical · QNX 8.0 x86-64 on QEMU · QNX SDP 8.0 · qcc**

A catheter robot freezes. Its tip stays still. The heart keeps moving. How long should the robot retain permission to hold that command?

SurgGate-RT puts that decision in a separate QNX supervisor. It checks the simulated tip against a moving target and gives each command an expiry based on its verified clearance. Before connecting a motor, engineers can test two costly mistakes in the same replay. Would a command stay active too long near the target? Would a shorter timeout interrupt a valid renewal farther away?

**[Try one fixed timer against both poses and inspect the QNX recordings](https://prohle.github.io/surggate-rt/)**

## Why command age matters

In our [original freeze trace](https://github.com/prohle/surggate-rt/blob/main/evidence/timeline/FREEZE.txt), the watchdog acted 27.881 ms after injection. The command was already 10.628 ms old. The total hold reached **38.509 ms**, beyond the 30 ms we had checked. Reconstructing the tip from its joints showed a miss against our modeled 2 mm margin.

## Would a fixed command timeout work?

We [tested three expiry rules](https://github.com/prohle/surggate-rt/tree/main/qnx/age) twice in one QNX binary. Every rule started its timer at acceptance and kept the same 30 ms heartbeat watchdog. We scheduled progress pulses every 5 ms and requested the next command at 40 ms.

- **Fixed 26 ms** withdrew slightly sooner than the lease near the target. Farther away, it interrupted both renewals.
- **Fixed 44 ms** allowed the far renewals. Near the target it kept the old command active at 40 ms, when modeled clearance was at most 1.652 mm.
- **Geometric expiry** withdrew near the target at command ages of 26.901 and 27.368 ms. Farther away, it accepted the next command at 40.960 and 41.178 ms.

The near pose had 34 ms of verified clearance. Reserving 5 ms for reaction and 3 ms for simulated braking left 26 ms. The far pose had 60 ms, leaving 52 ms. No single deadline can be both at most 26 ms and later than 40 ms. The [proof](https://github.com/prohle/surggate-rt/blob/main/docs/assurance.md) covers these objectives under the stated assumptions. Other adaptive policies could also meet them.

## What runs on QNX

The [controller](https://github.com/prohle/surggate-rt/blob/main/qnx/lease/controller.c) offers joint commands synchronously. The [supervisor](https://github.com/prohle/surggate-rt/blob/main/qnx/lease/supervisor.c) checks sender, sequence, tip position and horizon. QNX MsgSend, MsgReceive and MsgReply put the grant in the supervisor’s hands. Timer pulses let it revoke permission even when the controller freezes. The earlier heartbeat or command deadline governs.

The comparison isolates this supervisor. [Live Studio](https://github.com/prohle/surggate-rt/blob/main/docs/live.md) also stops after 25 ms of input silence, so the 40 ms experiment cannot establish a throughput gain there. Two separate Studio runs each checked 636 accepted commands and eight faults. After a freeze, the replacement held twice, reached RUN on the third command and sustained 60 more.

## What an engineer can check

[Export a matched freeze report](https://prohle.github.io/surggate-rt/lease-lab.html), inspect the [independent calculation](https://github.com/prohle/surggate-rt/blob/main/evaluation/age.py) for the fixed-age experiment or [reproduce the QNX setup](https://github.com/prohle/surggate-rt/blob/main/docs/codelab.md). We retained failed attempts, including an [unexplained earlier watchdog trip](https://github.com/prohle/surggate-rt/tree/0e8f1d5119635488857cabbe1abd3d7ef01e81db/evidence/release-8c836e5).

In a [separate recovery experiment](https://github.com/prohle/surggate-rt/blob/main/docs/leases.md), three pilot cases failed because the requested recovery pose lost clearance. We changed the pose, kept the limits and completed all 20 revised recoveries. Both sets of records are public.

## What goes on the bench next?

The [controller and supervisor compile for 64-bit Arm](https://github.com/prohle/surggate-rt/blob/main/evidence/live/release/arm.txt). Our next test is to replay the same faults under load on a [Raspberry Pi 5 with a matching QNX image](https://github.com/prohle/surggate-rt/blob/main/docs/hardware.md) and motors disconnected. An isolated test rig would then record permission withdrawal, output cutoff and motion stopping on a common clock. Only a measured stopping bound could replace the assumed braking interval for that rig.

The motion is synthetic, derived from ModularCirc ventricular volume. The actuator is simulated and the TCP peer is project-authored. Physical stopping, external-controller integration, clinical performance and impact on independent engineers remain unverified.
