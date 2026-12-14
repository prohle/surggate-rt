# What can a release engineer conclude?

**Decision being supported.** Does this simulated robot controller deserve further isolated bench testing? A false pass could hide a stale command. A false hold could interrupt an acceptable test stream. The [three-policy experiment](../qnx/compare/README.md) reproduces both effects. These checks have no authority over a physical device.

## Requirements, failure modes and evidence

| Project requirement | Failure being checked | Evidence and pass criterion |
|---|---|---|
| P1–P2. Compare scheduled expiry policies | A single command timer achieves both objectives | With fresh heartbeats and expiry winning ties, the near reserve requires T + 8 ≤ 34 ms. Uninterrupted far renewal requires T > 40 ms. No constant T satisfies both. The [two checked horizons](../qnx/age/README.md) yield 26 and 52 ms after reserve. This proves a scheduling tradeoff for these inputs only. |
| T1–T3. Bound the lifetime of a held command | Progress pulses extend stale authority | [Solver](../evaluation/assurance/prove.py) proves the earlier deadline and conditional stopping bound. [QNX comparison](../evidence/compare/first/report.json) must show revocation despite fresh pulses. |
| A1–A6. Require three consecutive grants in an active session | Fresh command after expiry inherits old RUN state | Prove the serialized counter update. Exercise [production event loop](../qnx/live/authority.h) with [host doubles](../evaluation/assurance/authority_test.c) at both deadlines. No early RUN or unauthorized change allowed. |
| A7. Reject zero, stale and skipped sequences | Invalid renewal gains authority | Prove the unsigned successor guard excludes rollover. Exercise the C validator and require denial. Operation at sequence exhaustion needs a fresh session with a new controller. |
| G1–G3. Check the entire modeled interval | Endpoint checks miss an interior minimum | Prove the axis projection identity and clamping bound. [Independent interval calculation](../evaluation/leases.py) must reconstruct at least 2.010 mm nominal clearance for each accepted live command over its horizon. |
| E1. Reject inconsistent evidence | Misleading release summary | [Live tests](../evaluation/test_live.py) and [comparison tests](../evaluation/test_compare.py) reject altered fields and incomplete trials. Preserve [failed attempts](../evidence/compare/pilot/). Use a trusted revision. Hashes alone do not authenticate logs. |

## The timing argument

In guest microseconds, let A be acceptance, H the verified horizon and B the latest qualifying heartbeat. Permission is scheduled to end at D = min(B + 30,000, A + H − 8,000). If the supervisor withdraws by D + 5,000 and modeled stopping takes at most 3,000 more, then

    halt ≤ D + 5,000 + 3,000 ≤ A + H.

The result holds for any qualifying B. The arithmetic leaves **zero slack** at equality. A reaction delay of 5,001 µs together with 3,000 µs braking can exceed the certified horizon by 1 µs. Crossing the horizon loses the guarantee. A geometric breach requires its own witness. Sensor age before acceptance, clock error, unobserved execution delay and physical motion would require separate bounds.

## What the checks establish

The [recorded run](../evidence/assurance/results.txt) covers 15 solver properties and five satisfiable boundary or counterexample checks. Each proof first requires consistent premises, then requires the negation to be unsatisfiable. Unknown or timeout fails the check. The counter starts at zero. A clear resets it, only a valid grant can increase it by one, and it saturates at three. Induction therefore excludes rearm before three approvals. The model assumes correct event classification and observes state after each serialized event. A failed reply can have a transient grant before withdrawal. The model does not prove absence of that transient or races.

For a stationary tip and center on the modeled axis, squared separation is the squared perpendicular distance plus squared distance along the axis. Clamping the projected tip to the swept interval minimizes the latter. Piecewise linear volume interpolation and monotone radius conversion bound the interval at knots and endpoints. Subtracting the synthetic 4 mm radius and at most 0.010 mm total position error from a nominal center distance of 6.010 mm leaves 2 mm. See [numerical method](proof.md) and [lease assumptions](leases.md). The solver reasons about exact arithmetic. Neither the floating-point implementation nor the fidelity of the anatomy follows from those identities.

The C harness executes the live event loop with simulated IPC, clocks, process state and termination. It crosses four prior counts, eight offsets around each deadline, twelve event types and two processing delays, totaling 6,144 cases. Sequential tests additionally cover rearm, restart and delayed processing. AddressSanitizer and UndefinedBehaviorSanitizer run on the host. [Eight seeded defects](../evaluation/assurance/mutations.py) must compile and trigger assertions. These checks do not reproduce kernel scheduling or prove C equivalence.

Independent reconstruction of two live captures checked 1,272 commands. Among eight geometric withdrawals across those captures and two benchmark runs, the smallest observed time remaining after deducting the assumed 3 ms brake interval was **4.004 ms**. This selected sample cannot bound future latency. The suite replays saved records. It does not boot a new guest.

## Reproduce on Linux x86-64

Use Python 3.11 or 3.12, GCC with sanitizer support, GNU patch and Bash. From the repository root run

```sh
python3 -m venv /tmp/surggate-assurance
source /tmp/surggate-assurance/bin/activate
python -m pip install --only-binary=:all: --require-hashes -r evaluation/assurance/requirements.txt
bash evaluation/assurance/check.sh
```

## Standards and open evidence

- A manufacturer considering the tool for production or quality management should evaluate its intended use, risks of incorrect automated decisions and needed assurance activities. The [FDA software assurance guidance](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/computer-software-assurance-production-and-quality-management-system-software) describes that setting. The [FDA modeling guidance](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/assessing-credibility-computational-modeling-and-simulation-medical-device-submissions) addresses model credibility for regulatory submissions. Model validation against relevant physical observations remains open.
- [IEC 62304](https://webstore.iec.ch/en/publication/6792) covers medical device software lifecycle processes. It excludes validation and final release of the complete device. Applying it would require an intended-use and classification assessment and documented lifecycle controls, including configuration, maintenance and problem resolution.
- [ISO 14971](https://www.iso.org/standard/14971) addresses device risk management. The manufacturer defines acceptance criteria. No cited standard supplies this project’s 2 mm margin, 0.010 mm uncertainty, 30 ms watchdog or 5 + 3 ms reserve. An actual device would need its own hazard analysis, justified limits, physical stop measurements, independent review and residual risk assessment.

This is a scoped engineering argument. No standards conformity, certification, clinical readiness or release approval is claimed. Keep the [external validation gates](external-review.md) open.
