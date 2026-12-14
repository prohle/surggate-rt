# Why a 28 ms stop can be too late for a 30 ms calculation

Open [the standalone lab](hold-lab.html) using **Download raw file**. No QNX installation, external JavaScript or network service is needed to run it. The experiment concerns one simulated catheter tip held still relative to a moving model. It cannot establish clinical or physical safety.

## 1. Test the last accepted command

Pick 35 ms and 2×. Make a prediction, then inspect the limiting frames. These are the first 6,000 requests per configuration in the [paired replay](../evidence/commands/), with many repeats of one synthetic beat. An independent [interval calculation](proof.md) minimizes over time between samples. The threshold is 2 mm from the surface of a sphere of radius 4 mm.

| Setting | All accepted points clear through | Earliest miss by | Frame within 2× block |
|---|---:|---:|---:|
| Prediction off | 32.258 ms | 32.259 ms | 503 |
| Prediction on | 42.784 ms | 42.785 ms | 501 |

At 2× the improvement is at least 42.784 − 32.259 = **10.525 ms**. Switch to 1×. Both first misses fall between 61.368 and 61.369 ms. This is a property of these exact outputs. Different startup histories can produce different commands at the same target phase. The microsecond interval describes the numerical search resolution.

## 2. Follow one freeze across processes

Choose **Fault timeline → Process freeze → Standard margin**. This short experiment starts with four input frames. It has its own prediction history. The [guest trace](../evidence/timeline/FREEZE.txt) and [host replies](../evidence/timeline/FREEZE.jsonl) identify PID 815128, frame 67, model phase 6 of 100.

| Marker | Guest monotonic time | Interpretation |
|---|---:|---|
| SG_ACCEPT | 20436.895 ms | Controller finished verification in RUN |
| FAULT_INJECT | 20447.523 ms | Supervisor recorded its intent to freeze |
| SG_STOP | 20475.404 ms | Supervisor set simulated ESTOP |

Injection to stop took 27.881 ms. The point was already 10.628 ms old when injection was logged. The acceptance-to-stop interval was **38.509 ms**. The supervisor uses the time of the last received heartbeat, a separate starting point.

The model calculation assumes phase 6 at acceptance and continued motion at 2×, even though test traffic pauses. It reconstructs the tip from the returned decimal joints. The [checker](../evaluation/check_timeline.py) expands the interval by 1 µs for rounded timestamp labels and checks an endpoint 1 µs before the reported stop. At that endpoint, clearance is at most **1.748157 mm**. The modeled point misses the margin. There is no physical measurement of contact. Transport age before acceptance, trace overhead, mechanical stopping and command tracking are outside this experiment.

Switch to **Loop stall**. Four SG_PROBE events from the same PID occur between SG_STALL and SG_STOP. The observation thread runs while control progress has ceased. It has no authority to renew the watchdog. In the process freeze recording there are zero such markers. Absence of markers alone is insufficient to identify an unknown fault.

After both faults, the supervisor reports a new PID. Two frames are held before RUN. The checker requires another 60 RUN replies, a span of at least 500 ms between guest acceptance markers, the same replacement PID and no extra trips through the final status sample. This finite observation window cannot prove ongoing reliability.

## 3. Change the geometry policy

Choose **Whole-cycle margin**. The optional [build patch](../qnx/cycle.patch) raises the measured-center motion allowance from 3.63 to 5.70 mm for SG_NAGHAVI. The 30 ms watchdog and input expiry settings remain unchanged. This changes the permissible tip position, not the guest's scheduling behavior.

The full range of the mapped radius is bounded above by 5.6920868556 mm. The mapping has a unit direction and volume interpolates monotonically on each segment. Thus an enclosing segment covers every phase, even if phase speed varies or reverses along the same curve. This does not cover other anatomies or motion outside that segment.

For the [whole-cycle capture](../evidence/cycle/cycle.json), the [checker](../evaluation/check_cycle.py) reconstructs each logged RUN point and projects it onto the entire segment using outward arithmetic. The minimum across 11,992 RUN points was bounded below by **2.094718 mm**. Eight holds carried no inflation. The two 6,000-request streams have the same respective digests as the standard build. At double speed with prediction on, mean reported correction rose from 2.382 to 3.375 mm. This is an average of rounded guest corrections over RUN replies. The additional clearance comes at a cost in fidelity to the request.

The [separate whole-cycle timing trials](../evidence/timeline/cycle/timeline.json) use different fault times. Compare clearance across the matched command streams. Do not infer a timing advantage from two unrelated injections.

The [pose study](pose-study.md) tests a second full-cycle design against this spherical allowance. It uses 1,152 different joint requests in a separate paired experiment.

## 4. Reproduce and challenge

From the repository root on Ubuntu with Python 3.11+ and GNU patch, run the offline checks.

```sh
python3 evaluation/test_timeline.py
python3 evaluation/build_hold_lab.py --check
```

The first command reconstructs the exact probe and whole-cycle C sources in temporary directories and checks their hashes against the guest build records. It also exercises missing trace markers and a corrupted recovery. The second independently regenerates the lab from the recorded evidence and verifies its contents. To rebuild locally, omit `--check`.

With [the QNX codelab prerequisites](codelab.md), run these separately. Each command starts and shuts down a disposable guest. The build applies patches to copies in its run directory. The baseline sources and published evidence stay unchanged.

```sh
QNX_TIMELINE=1 bash qnx/scripts/run-target.sh
QNX_CYCLE=1 QNX_TIMELINE=1 bash qnx/scripts/run-target.sh
QNX_CYCLE=1 QNX_CAPTURE=1 bash qnx/scripts/run-target.sh
```

The timeline patch records an acceptance marker after the RUN decision, the stop marker inside the supervisor state lock and an independent thread marker every approximately 5 ms. Trace instrumentation can affect scheduling. Native results vary. Experiment directories include source digests, instrumented source and binary digests, host replies, guest state and decoded trace markers. Raw instrumented traces stay in the local run directories.

## 5. Inspect unsuccessful attempts

The first [instrumented trial](../evidence/timeline/interrupted/) opened a connection per command and lost RUN on the ninth post-rearm frame with INPUT_TIMEOUT. The revised sustained test and Studio reuse the connection. A later [additional whole-cycle run](../evidence/timeline/interrupted/early-exit/) reported process exit code 2 after the stall request without a watchdog trip. That run failed the test. The exact exit cause is unresolved. The successful pairs illustrate specific observations, not a success rate. The [earlier repeat trip](../evidence/review/retrip.json) motivated the longer recovery check.

## 6. Evaluate the diagnosis exercise

The timed exercise uses curated clues from known cases. It runs locally, randomizes order and reports individual times without sending data. For a usability study, recruit independent engineers, counterbalance basic log review and lab review, use matched unseen cases, record correct diagnoses and elapsed time, and retain unsuccessful attempts. These practice questions alone cannot substantiate time savings.

## Studio follow-up

The exit code alone cannot identify the failing call. In the earlier controller SIGUSR1 could interrupt a resource manager or control operation. Studio now blocks this signal before worker creation and gives a dedicated waiter the sole job of recording the stall request. Only the control loop acts on it. The [Studio verification](../evidence/timeline/studio/timeline.json) passed the instrumented stall and freeze tests with this change. A live browser test also observed ESTOP → ESTOP → RUN after pause, stall and freeze. This reduces signal-handling ambiguity. It cannot establish that every cause of premature exit has been eliminated.
