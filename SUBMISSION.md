# SurgGate-RT | When a heartbeat outlives a command

**Robotics & Medical · QNX 8.0 x86-64 on QEMU · QNX SDP 8.0 · qcc**

[Make a 30-second RUN or HOLD decision](https://prohle.github.io/surggate-rt/challenge.html) · [Try the command lab](https://prohle.github.io/surggate-rt/lease-lab.html) · [Reproduce it on QNX](https://github.com/prohle/surggate-rt/blob/main/docs/codelab.md)

## The stop looked fast enough

Our simulated catheter controller froze. The watchdog stopped the actuator **27.881 ms** after injection. We had checked clearance for 30 ms. Why did the tip miss its 2 mm margin?

The [guest trace](https://github.com/prohle/surggate-rt/blob/main/evidence/timeline/FREEZE.txt) showed that the last command was already 10.628 ms old when the fault started. The moving model kept advancing for a total hold of **38.509 ms**. Checking the heartbeat alone answered the wrong question.

## Give each command an expiry

We built a QNX fault lab for engineers deciding whether to release robot control software for further bench testing. Each command carries its sequence, joint vector, monotonic acceptance time and a geometric expiry. The [controller](https://github.com/prohle/surggate-rt/blob/main/qnx/lease/controller.c) sends the offer synchronously. A [separate supervisor](https://github.com/prohle/surggate-rt/blob/main/qnx/lease/supervisor.c) checks the sender and sequence, reconstructs the tip and recomputes the horizon. A fresh heartbeat cannot extend the geometry deadline.

QNX MsgSend, MsgReceive and MsgReply make the supervisor responsible for the grant. Kernel timer pulses let it withdraw authority when the controller cannot run. A replacement must earn permission again.

## Freeze the same command

We replayed the same four joint vectors in two fresh controllers. Both requested a freeze 11 ms after acceptance. The actual offsets were 11.926 and 11.228 ms. In these [two guest recordings](https://github.com/prohle/surggate-rt/blob/main/evidence/leases/release/events.txt), the outcomes differed.

- **Heartbeat only** stopped at a command age of **42.847 ms**. The model showed at most 1.511 mm clearance just before revocation.
- **Heartbeat plus lease** stopped at **27.062 ms**. The independently checked lower bound stayed above 2.353 mm through the assumed stopping interval.

The simulated point had a 34 ms verified horizon. We reserved 5 ms for reaction and 3 ms for braking. The supervisor acted 1.062 ms after the 26 ms deadline. We include that delay in the check. These observations do not guarantee future timing.

## Could we just shorten the watchdog?

We tried. In [two QNX runs](https://github.com/prohle/surggate-rt/tree/main/qnx/compare), both 30 ms and 20 ms watchdogs kept resetting when heartbeats arrived without new commands. At 40 ms the tip had at most 1.652 mm of modeled clearance. The lease withdrew permission at 26.960 and 26.973 ms.

At a farther pose, we scheduled a renewal after a 24 ms gap without pulses. The 20 ms timer interrupted both trials. The lease accepted both renewals. This isolated benchmark compares expiry rules. Live Studio also enforces a 25 ms input timeout. The [failed pilot](https://github.com/prohle/surggate-rt/tree/main/evidence/compare/pilot) is included.

## Give another engineer the evidence

In the [lab](https://prohle.github.io/surggate-rt/lease-lab.html), choose **Inspect** and follow the new PID through two holds, RUN and 60 more RUN replies. Try **Blind review**. A missing heartbeat alone cannot distinguish a process freeze from a loop stall. Sometimes the correct conclusion is insufficient evidence.

Export the report and run the [independent Python verifier](https://github.com/prohle/surggate-rt/blob/main/evaluation/leases.py). It rebuilds tip positions from joints and checks motion between samples. The report retains three pilot recovery failures. We changed an unsuitable recovery pose, kept the limits, and completed all 20 revised recovery sequences across idle and loaded guests. An earlier Studio watchdog trip remains [unexplained](https://github.com/prohle/surggate-rt/tree/0e8f1d5119635488857cabbe1abd3d7ef01e81db/evidence/release-8c836e5).

In [live Studio](https://github.com/prohle/surggate-rt/blob/main/docs/live.md), a separate project-authored TCP peer and the Studio client exercised the same QNX controller. Two clean runs each checked 636 accepted commands and eight withdrawals. On freeze, the geometric lease withdrew permission at 26.286 and 26.360 ms of command age, before the watchdog restarted the controller. The reports include an interrupted development run.

The [separate pose explorer](https://prohle.github.io/surggate-rt/hold-lab.html#poses) compares two policies on 1,152 identical requests. The paired benchmark uses a scripted source, a simulated actuator and synthetic motion derived from ModularCirc or a bounded linear envelope. Physical stopping, clinical safety and developer time savings remain unvalidated.
