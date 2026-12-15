# SurgGate-RT release plan

Target Robotics & Medical, the Grand Prize and the QNX-specific technology bonus. Submit the codelab link too. The [rules](https://qnx.devpost.com/rules) give implementation, design, impact and innovation equal weight. Implementation breaks the first tie. Deadline is December 15, 2026 at 2 pm Eastern. No ranking or prize is assured.

## Final review path

- [x] Lead Robotics & Medical with the simulated robot’s QNX authority decision. Use the fault lab to verify it.
- [x] Predeclare and run the fixed command-age comparison twice on QNX at `34a33c2`. Preserve both runs and the near-pose tie in scheduled limits. [Data and reasoning](qnx/age/README.md).
- [x] Reconstruct the two campaigns and two distinct Studio captures on [one review page](https://prohle.github.io/surggate-rt/). Separate assumptions, measured delays and older failures.
- [x] Prepare the updated 2:59 Mira master at `local/story4k/SurgGate-4K-master.mp4`. The replacement opening gives the heart 1.25 seconds on screen before the opening phrase “Every second”. Check the isolated first word and replay each export from one second in. Mira uses a warm delivery across 62 takes. Show the stationary tip losing its gap, then compare the watchdog alone with the same watchdog plus a lease in separate matched trials. The narration names ModularCirc and The Alan Turing Institute. The freeze timeline identifies the source log and frame, and the video description links both sources. Review `local/story4k/Heart-opening.mp4` and the full preview before publication. The 20 scenes use animated anatomy, replay footage, timelines, diagrams and a working slider without slide numbers. The opening shows the whole heart inside its translucent outer sac, then reveals the electrical pathway, heart muscle, chambers and valves before the illustrative cutaway of the catheter inside the aorta. The closing minute explains the value of per-command deadlines, repeated fault tests, independent checks, retained pilot failures, the Arm build and the proposed board and instrumented bench tests. It supersedes prior video candidates.
- [ ] Obtain approval for this exact video before YouTube upload. Check access anonymously and confirm the final Devpost entry.
- [ ] Collect independent engineer outcomes, an external-controller reproduction and physical stopping measurements before making those claims. Earlier unexplained Studio failures remain open.

## Engineering and evidence

- [x] Consolidate 6fd6766 into main and preserve existing work. The original private remote pointed at 0efdfc3. Keep the [prior audit](evidence/audit-6fd6766/AUDIT.md) separate from new measurements.
- [x] Require control-loop progress for heartbeat pulses. Demonstrate input silence, a loop stall, a process freeze and a crash from confirmed RUN. Require ESTOP, a changed PID for restarts and two holds before rearming. Distinguish the 30 ms heartbeat threshold from measured stop latency, the 30 ms held-point argument and the 25 ms replay expiry threshold. The generic stream retains its 200 ms timeout.
- [x] Verify qcc build, thread priorities, resource managers, fault events in a fresh kernel trace, replay and checksums on QNX 8.0 QEMU. Record the tested revision. Reproduce from a clean checkout.
- [x] Compare prediction on and off with identical scripted inputs. Show both clearance and forecast error. Disclose the single model, synthetic axis, discrete commands and absence of clinical validation.
- [x] Repair guest launch and SSH reproducibility without bypassing host verification. Teach the setup and fault diagnosis in a portable codelab.
- [x] Lead with one live dashboard. Show proposed versus corrected commands, inflation, independent supervisor status, and recovery. Make offline and stopped states distinct. Test in a browser.
- [x] Replace outdated submission copy, prioritize target evidence over Windows results and record a public-ready demonstration under three minutes. Explain the engineering use case and the QNX mechanisms.

## Results and scoring priorities

| Criterion | What a judge can check |
|---|---|
| Implementation | [Build](evidence/qnx/build.txt), [priorities](evidence/qnx/guest.txt), [pulse trace](evidence/qnx/trace.txt) and [live tests](evidence/qnx/edges.txt) |
| Design | [Captioned 1:58 walkthrough](docs/media/surggate-qnx.mp4), single dashboard and independently polled supervisor. Browser checks covered pause, freeze, stall, recovery and 390 px layout. |
| Impact | [Engineering use case](SUBMISSION.md) distinguishes lost input, crash and a stuck control loop before a team connects hardware. |
| Innovation | [Controlled comparison](evidence/qnx/control.json) preserves the geometric allowance when prediction is disabled. At 2× prediction adds 1.316 mm to the lowest sampled clearance. |

The audit identified a freeze test starting in ESTOP. Both new runs require confirmed RUN first. The controller loop now sends pulses itself. A dedicated STALL experiment covers a blocked loop. The dashboard displays actual supervisor data independently of command telemetry. Two unplanned watchdog trips occurred during an early interactive rehearsal under load. They are a reason to test real hardware before making timing claims.

The [first clean checkout](evidence/qnx/revision.txt) and [newly built image](evidence/qnx/fresh-image/revision.txt) use 18e7769. Both passed seven unit tests, sixteen live checks, thirteen fault trials and two 6,000-frame replays. Ten freeze trials per run gave median stop intervals of 26.59 ms and 27.70 ms respectively. The raw trial files keep the two experiments separate. Both pairs of replay reports matched byte for byte. See the [record checker](evaluation/check_evidence.py).

The new codelab replaces the host-specific WSL invocation. The tested QEMU CPU configuration resolved the SSH startup fault on both images. No login key, SDK or guest image is included. The [demo](docs/demo_script_2m50s.md) uses only the project's live interface, English captions and target evidence, with no music. The optional 3D view uses internet-hosted Three.js, OrbitControls, Tailwind and fonts. The [model license](cardiac/ModularCirc-LICENSE) is included. Independent entrant review of rights and eligibility remains necessary.

## Judge access without a guest

- [x] Add a [self-contained trace viewer](docs/trace-lab.html) for the two instrumented captures and 20 separate freeze trials. Verify the recorded PIDs and injection-to-stop times. Test the event and trial selectors offline at widths of 390 and 1440 pixels.
- [x] Include the trace exercise in the codelab and check the generated file against the evidence in CI.
- [x] Prepare [YouTube metadata and chapters](docs/youtube.txt), remove the local-only link from Devpost copy and fill the repository About description and topics.

## Technical evidence and 4K review

- [x] Separate the open-source circulation model from invented geometry, actuator behavior and observed guest timings in the [proof](docs/proof.md).
- [x] Preserve paired QNX replies from two complete captures (24,000 replies total), enclose the continuous clearance minimum and test rejection of corrupted or unsafe replies in CI.
- [x] Produce a 2:59 UHD review cut with Mira narration, captions and a 48 kHz stereo 32-bit PCM master. Keep it local pending review.
- [ ] Entrant reviews the exact video and confirms publication. The earlier silent repository video is a separate demonstration.

## Release gates

- [x] Check tracked evidence for personal paths and credentials, confirm local source hashes, review the captioned video and retain the original license notice.
- [x] Private main release b09c7ee passed [CI](https://github.com/prohle/surggate-rt/actions/runs/49363797633). An authenticated clean GitHub clone passed the evidence checker and full video decode. GitHub detected MIT.
- [x] Public repository, detected MIT license and anonymous clone verified.
- [x] Confirm hackathon registration through the authenticated My projects page and create the SurgGate-RT draft. Devpost saved the project name and elevator pitch.
- [ ] Entrant confirms legal eligibility, original work, contributor permissions, team details and personal survey responses.
- [ ] Upload the approved 4K master as Public on YouTube. Verify playback while logged out.
- [x] Prepare the [project story](SUBMISSION.md), dashboard screenshot, technology tags, repository URL, build instructions, QNX explanation and AI disclosure. Select Robotics & Medical and enter the codelab in its dedicated field in the draft.
- [ ] Save and reopen Project details and Additional info to verify all entries, including the public YouTube URL and [codelab link](docs/devpost_submission.md).
- [ ] Verify the repository, video and tutorial links logged out, then confirm Devpost submission before the deadline.

## Competitive audit of 3b379bd

See [review findings and evidence](docs/competition-audit.md) for scope and acceptance criteria.

- [x] Reproduce the QNX suite, preserve a repeat watchdog trip and the successful fresh run, and bracket the first modeled margin miss on both command recordings.
- [x] Instrument guest command age at stop and measure sustained recovery under continued input, retaining every failed attempt.
- [x] Show the difference between process health and control-loop progress, label stale dashboard samples and add the 35 ms offline challenge.
- [ ] Obtain a timed independent diagnosis exercise before claiming developer time savings.


## Release candidate with command-age evidence

- [x] Capture the short-history miss, verify an optional whole-cycle policy with 12,000 new QNX replies, and disclose the additional correction in the [worked solution](docs/decision-lab.md).
- [x] Test the [offline lab](docs/hold-lab.html) at 390 and 1440 px and exercise pause, stall, freeze and rearm in a browser against the live QNX whole-cycle build.
- [x] Create a local timed exercise for independent reviewers. No independent completion-time result is claimed.
- [x] Prepare the revised Mira-narrated 2:59 video under `local/final4k` and update the submission and chapters. The earlier `local/review4k` version is superseded.
- [x] Isolate Studio stall requests in a dedicated signal waiter and retest. The exact cause of the earlier exit code 2 remains unresolved.

## Grand Prize review of 27b7663

The [official rules](https://qnx.devpost.com/rules) give four criteria equal weight. The earlier release had a convincing freeze trace but relied on two repeated poses for its main correction comparison. This review adds a directly testable engineering choice and retains the original recordings.

- [x] Implementation. Build the optional capsule policy with qcc, require the post-IK path check, reject off-path replay input and test recovery. Preserve baseline hashes.
- [x] Innovation. Compare the two whole-cycle policies with identical 1,152-pose input streams. Separate shared decisions from extra acceptances and account for all holds.
- [x] Design. Add an offline pose explorer, test all cells at 390 and 1440 px, and display the capsule in Studio.
- [x] Impact. Provide a repeatable engineering exercise with measured correction and full-cycle clearance. Independent usability, physical testing and clinical validation remain outside these results.
- [x] Update the 2:59 narration, captions, video, tutorial and submission story. The previous review master was `local/judges4k/SurgGate-4K-master.mp4`. It supersedes both earlier review cuts.
- [ ] Complete the publication and entrant-controlled release gates above. No competitor scores or reliable win probability are available.

## Hardware readiness in the demo

- [x] Cross-compile the baseline, sphere and capsule versions for QNX 8.0 Arm64. Record [ELF checks](evidence/arm/build.txt) separately from x86-64 QEMU results.
- [x] Show candidate boards at 2:31 and the isolated bench test at 2:41. Link the [requirements and remaining work](docs/hardware.md) from the submission.
- [x] Revise the narration, captions and chapters. The previous hardware cut was `local/hardware4k/SurgGate-4K-master.mp4`. It supersedes the judges4k cut. Keep it local pending user review.
- [ ] Future validation requires a physical board and isolated test equipment. No physical performance claim is part of this submission.

## Opening and voice mix

- [x] Restore the first cut’s spoken explanation. Start on a drift frame where the requested and corrected catheter tip positions are distinct. Label the moving artery opening and keep a color key on later plots.
- [x] Raise the narration from −15.9 to −13.1 LUFS integrated. The 48 kHz stereo PCM master measured −1.7 dBTP. The AAC copy is for playback compatibility.
- [x] Update the captions and chapters. Review `local/dot4k/SurgGate-4K-master.mp4` before any upload. This cut replaces the hardware4k candidate.

## Public release and judge verification

- [x] Confirm public access and MIT detection. Enable GitHub Pages deployment from main.
- [x] Lead with command age, independent reconstruction and paired decisions. Provide [direct lab access](https://prohle.github.io/surggate-rt/) and keep both standalone downloads.
- Retain every new target attempt by commit, including failures. Check the standard build, sustained recovery with both faults and paired geometry sweeps. Keep the original traces behind the demo separate.
- Confirm anonymous clone, live Pages and CI on the same revision before linking the submission. Video approval and entrant attestations remain separate release gates.

## Final engineering review

- [x] Distinguish missing input from lost control progress. Require independent evidence before attributing an unknown watchdog trip to a process freeze or loop stall.
- [x] Read the versioned geometry policy from Studio guest replies and hide the motion overlay for missing or unknown policies. Build variants remain separate.
- [x] Add a 12-fault Studio soak with 500 consecutive RUN replies after every recovery. Preserve failures separately from archived measurements.
- Review the revised local candidate `local/age4k/SurgGate-4K-master.mp4`. It supersedes dot4k and closes on command age, recorded recovery and frame 9.

## Geometric command authority

The [predeclared experiment](docs/lease-protocol.md) compares fixed and leased authority on the same archived joint input. Preserve every attempt and validate the supervisor clock, sequence, geometry, revocation and recovery independently. Keep simulation, hardware and user-study claims separate.

- [x] Record the paired QNX run and all 20 pilot and release cases. Check archived joint reconstruction, per-command expiry, stop timing and sustained recovery. Preserve incomplete pilot denial evidence.
- [x] Add the hosted [release lab](https://prohle.github.io/surggate-rt/lease-lab.html), offline report export, blind crossover exercise, mutation and sanitizer tests, and a negative Studio actuator-writer check.
- [x] Produce the Mira-narrated 2:59 4K candidate `local/lease4k/SurgGate-4K-master.mp4`. It replaces the age4k cut and remains local pending review.
- [ ] Recruit independent engineers with consent and evaluate blinded outcomes. No user benefit numbers are claimed.
- [ ] Obtain a supported physical board and independent stop instrumentation. The AArch64 cross-build alone cannot validate execution or physical stopping.
- [ ] Resolve historical unattributed disconnects, exit code 2 and the extra Studio trip if additional diagnostics become available. See [limits and evidence](docs/leases.md).

## Live authority and external evidence

- [x] Move command expiry into the default Studio TCP path. Retain the fixed control for paired experiments. Publish [two clean runs](docs/live.md) of e33ef0f, all three pilots, the rejected writer check, socket diagnostics, offline reconstruction and AArch64 cross-build.
- [x] Exercise a separate project-authored peer and Studio on QNX. Verify withdrawal and 63 post-fault replies after each of eight cases. Preserve the interrupted pilot without changing thresholds.
- [x] Add [bench and engineer export checks](docs/external-review.md) and tests for invalid or missing records.
- [ ] Obtain independent controller captures with implementation provenance. A project-authored peer covers the software interface only.
- [ ] Collect common-clock independent physical motion records. Retain the assumed 5 ms plus 3 ms reserve until a separate physical analysis is justified.
- [ ] Collect consented independent crossover results. The historical failure investigations above remain open where the original records lack discriminating events.
- [x] Isolate dashboard pause and stall from TCP shutdown. Repeat the full preflight and HTTP controls twice, retaining the original disconnect observation.

## Three-policy demonstration and judge challenge

- [x] Predeclare the nine-case comparison, retain the interrupted pilot, then run two clean QNX 8.0 guests at `20dd130`. Verify the identical binary, all 18 recoveries, pulse deadlines, clearance witnesses and renewal timing. [Protocol and measurements](qnx/compare/README.md)
- [x] Build [RUN or HOLD](docs/challenge.html) from checked logs. Test both choices at 1440, 390 and 320 pixels, switch recordings, export JSON and verify it offline. Link the challenge from the project page, submission and codelab.
- [x] Produce the revised local 2:59 Mira candidate `local/win4k/SurgGate-4K-master.mp4` with a review preview and English captions. It replaces the lease4k candidate. Keep the original QNX freeze, two-policy benchmark, three-policy study and live Studio results separate on screen.
- [ ] Entrant reviews this exact candidate before video publication. Complete the YouTube and Devpost gates above. No physical performance, third-party controller or user-study claim has been added.

## Assurance of the simulation

- [x] Add [executable proof obligations and hazard mapping](docs/assurance.md), host checks against the actual supervisor loop, seeded fault detection, recorded evidence replay and CI.
- [ ] Device-specific acceptance criteria, physical stopping bounds, lifecycle records, external validation and any applicable conformity assessment remain separate from the software tests.
