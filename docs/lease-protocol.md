# Command authority experiment v1

Declared before running the campaign. The unit is one simulated command in a disposable QNX 8.0 x86-64 QEMU guest. There is no motor. The comparison uses the four returned joint vectors and phases from the archived freeze ending in controller frame 67. Identical replay inputs and a requested injection phase control the comparison. QEMU scheduling is free to vary.

## Primary comparison

Give the last accepted command a final heartbeat at about 11 ms of age and suspend its controller with SIGSTOP. Compare heartbeat-only with dual expiry. Hold the tip fixed. Model Naghavi motion from phase 6 at twice the nominal rate, linearly interpolating volume between 10 ms knots. Independently reconstruct the tip from joints. A baseline miss requires a witness below 2 mm at or before the actual software stop. A lease pass requires revocation by the earlier deadline plus 5 ms and clearance through the observed stop plus 3 ms. The 5 ms reaction and 3 ms stopping budgets are simulation assumptions. Their sum is deducted before authorization. Neither is a physical measurement.

## Secondary campaign

Seed 20261215. Run freeze, loop stall, crash, silence, malformed input, disconnect, sequence replay and off-model input under idle and guest CPU load. Vary injection offsets across the command interval, including near expiry. Exercise 1× and 2× replay and an alternate bounded linear path. Require a stop, a different PID in the reset fixture, two holds then RUN and 60 more consecutive RUN replies over at least 500 ms. Log every attempt. Any missing event, early loss of authority, unexpected grant or missed deadline prevents release. A failure is never overwritten by a retry. Keep the original standard and Studio failure logs separate.

## Human evaluation protocol

Recruit independent robotics or controls engineers with informed consent. Assign a random anonymous ID. Alternate arm order across participants using randomized balanced blocks. Use disjoint, counterbalanced case sets with matched fault types. Compare time-stamped logs alone against the same information with the release lab. Include input loss, known process suspension, loop stall with probe progress, lease expiry with fresh pulses and cases with insufficient evidence. Give no feedback between arms. Record elapsed time from presentation through a decision and written justification. Count justified correct diagnoses, unsafe releases and correctly withheld diagnoses. Report paired differences and every incomplete attempt. Publish only reviewed, consented, anonymized records. No human outcome data have been collected.
