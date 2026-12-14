# Can we keep the clearance and move the tip less?

Download [the decision lab](hold-lab.html) with **Download raw file**, open it locally and select **04 Pose explorer**. Set insertion to 0 mm and inspect guest frame 9 at pitch −60° and yaw +20°. The sphere withheld the command. The capsule accepted a corrected point. Try the peach cells to see where both policies withheld commands.

## Two ways to protect a fixed point

The [first full-cycle policy](../qnx/cycle.patch) adds 5.70 mm to the 6 mm center-distance requirement around the current target. This covers motion in every direction. Our replay moves along one known line. The [capsule policy](../qnx/capsule.patch) uses this additional assumption. Both keep the measured and predicted checks, inverse kinematics, reconstructed-tip post-check, inflation interlock and three-frame rearming rule. The watchdog settings are unchanged.

Let b = (−11, 0, 10) and e = (−0.8, 0, 0.6). The [volume mapping](proof.md) puts all centers on b + ue. Directed radius bounds place u inside [−2.976, 2.717] mm. Since e has unit length, the minimum of ‖p − b − ue‖² occurs at the projection of p − b onto e, clamped to that interval. Testing distance to that closest point tests the entire line segment, including between volume samples. In 3D the excluded region is a capsule.

The new controller uses a 6.10 mm capsule radius, including 0.10 mm of extra geometric reserve. It projects candidate tips outward, solves for joints, reconstructs the tip and repeats the distance check. A replay center more than 0.00001 mm from the segment fails verification. The post-check can reject a candidate even when projection succeeded. This is a feasibility test, with no claim of optimality. A different anatomy or motion axis requires a different model.

## Paired QNX 8.0 experiment

The [input generator](../evaluation/pose_sweep.py) sends three warm-up frames followed by a deterministic shuffle of all 16 pitch angles, 9 yaw angles and 8 insertion depths. The seed is 20261215. It advances the synthetic phase by 1, 2, 2, 1, 1, 2, 1 knots repeatedly, sends the same timestamp sequence to both QEMU guests and requests inflation with prediction enabled. Both [sphere](../evidence/sweep/sphere/input.txt) and [capsule](../evidence/sweep/capsule/input.txt) request streams have identical hashes.

| Outcome across the 1,152 grid requests | Sphere | Capsule |
|---|---:|---:|
| Accepted | 944 | 1,131 |
| Final check failed | 81 | 7 |
| Held while rearming | 127 | 14 |
| All holds | 208 | 21 |
| Full-cycle surface clearance lower bound on accepted tips | 2.134466 mm | 2.100958 mm |
| Mean tip correction on 944 shared RUN frames | ≥ 3.437799 mm | ≤ 1.037462 mm |

The capsule accepted all 944 poses accepted by the sphere and 187 more. Of the shared frames, 786 had provably smaller correction with the capsule, zero had provably smaller correction with the sphere, and 158 could not be distinguished at the comparison resolution. The [paired reduction](../evidence/sweep/comparison.json) is at least **69.82%**. This is a reduction in mean Euclidean correction, not a percentage change in clinical risk. Comparing only the shared frames prevents different acceptance counts from distorting the mean.

The comparator reconstructs each requested and returned tip from the joint values using [outward interval arithmetic](../evaluation/certify_commands.py). It sums downward-rounded sphere corrections and upward-rounded capsule corrections in millionths of a millimeter. Dividing those conservative sums bounds the reduction. It independently checks the minimum distance over the whole target segment for each accepted point. The [lab verifier](../evaluation/check_sweep.py) also checks the rearm sequence, source manifests, reported coordinates and post-check counts.

**Limits.** This is one deliberately discontinuous stress sequence on one synthetic curve. The poses are requests, not a physically feasible route. History affects the predictor and the two holds after a rejected command. The observations do not establish performance for other orders, moving tools or patients. The tighter geometry assumes a known motion path. The sphere retained a slightly higher minimum clearance bound in this experiment. An additional Studio attempt disconnected after 56 replies and was excluded from the two completed captures. Its cause was not established. The [fresh Studio retry](../evidence/sweep/studio/) matched the capsule build frame by frame on acceptance and reconstructed correction intervals. The live browser then demonstrated pause, stall and freeze, each followed by two holds and RUN.

## Reproduce

From the repository root with Python 3.11+ and GNU patch, verify the recorded inputs, arithmetic and interactive lab.

```sh
python3 evaluation/check_sweep.py
python3 evaluation/check_cycle.py evidence/capsule
python3 evaluation/test_timeline.py
python3 evaluation/test_capsule.py
python3 evaluation/build_hold_lab.py --check
```

The compiled negative control uses GCC on Linux. It sends a point off the path and checks that simulated inflation stays off and three qualifying commands are required to resume. Another test inserts an unsafe RUN reply into a temporary log and requires rejection.

With the [QNX codelab prerequisites](codelab.md), run each experiment separately. The scripts apply patches to disposable copies. They leave the original source and archived evidence intact.

```sh
QNX_CYCLE=1 QNX_SWEEP=1 bash qnx/scripts/run-target.sh
QNX_CAPSULE=1 QNX_SWEEP=1 bash qnx/scripts/run-target.sh
QNX_CAPSULE=1 QNX_CAPTURE=1 bash qnx/scripts/run-target.sh
```

The last command repeats the original two-pose replay. On its [12,000 replies](../evidence/capsule/cycle.json), 11,992 RUN points cleared the entire beat by at least 2.101600 mm. At 2× with prediction, the average reported correction was 2.3674 mm versus 3.3752 mm for the [sphere](../evidence/cycle/cycle.json). This is a separate experiment from the pose grid.

For interactive use append `--studio` to the capsule sweep command. This also applies the Studio signal-routing patch. Select **Introduce drift** to see the full path outline. The dashboard is an X–Z projection of a 3D check.
