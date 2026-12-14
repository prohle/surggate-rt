# SurgGate-RT | Testing a robot command against a beating target

Robotics & Medical · QNX 8.0 x86_64 on QEMU · QNX SDP 8.0 gcc_ntox86_64

A planner can be confident and still aim at the wrong point. SurgGate makes that failure repeatable without a robot. Our synthetic catheter planner drifts toward a moving exclusion zone. The gate reconstructs the tip from the corrected joints before it accepts the command. Reviewers can see the requested point, the accepted point and the inflation interlock in one experiment.

The replay derives motion from the open-source ModularCirc Naghavi model. We disclose the synthetic mapping and bound its motion between samples. An independent Python checker evaluates the C gate. On our Windows reference run, 1,875 of 6,000 requested points missed the simulated margin. The gate accepted 5,996 corrected or unchanged commands with zero observed misses and held four during verification.

On QNX the controller and supervisor are separate processes. Inspect qnx/src/surggate_rt.c for ClockCycles and the arm resource manager. Inspect qnx/src/surggate_supervisor.c for kernel pulses, the timer, actuator resource manager and restart logic. The codelab contrasts a paused process with stopped input. These experiments measure a simulator. They provide no clinical or physical-device guarantee.

## Recording plan

- 0:00–0:25 — Show the problem and switch on collision.
- 0:25–0:50 — Show uname, pidin and both device reads in the QNX guest.
- 0:50–1:30 — Request inflation, double replay speed and explain the held-point bound.
- 1:30–2:10 — Show input timeout, process freeze, changed PID and re-verification.
- 2:10–2:45 — Show the fresh QNX report, simulation limitations and reproduction commands.

## Before submitting

Run the target codelab on this revision. Include the resulting evidence and review logs for personal information. Replace any old Devpost draft. Confirm a public repository with a detected MIT license, a public YouTube demonstration under three minutes and the codelab URL. The bundled Windows clip is supporting footage only.
