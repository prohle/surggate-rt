# External evidence review

No physical measurements or human outcomes are included. Keep raw records outside the public checkout until they have been independently reviewed and cleared for publication. The [offline intake tool](../evaluation/external_review.py) performs arithmetic and consistency checks only. Its [unit tests](../evaluation/test_live.py) use synthetic examples.

## Bench observations

Run `python3 evaluation/external_review.py bench /path/to/bench`. The directory must contain a manifest.json with these fields.

| Field | Required content |
|---|---|
| source, clock, observable | `physical`, `common_us`, `independent_motion` respectively |
| instrument, halt_definition | Instrument and calibration reference, independent motion criterion and observation interval |
| edge_uncertainty_us | Positive integer uncertainty per edge including synchronization, sensor and sample errors |
| planned | List of unique trial IDs fixed before capture |
| sha256 | SHA-256 of the exact edges.jsonl bytes |

Each line of edges.jsonl must contain an `id` and nonnegative integer timestamps `accept_us`, `deadline_us`, `revoke_us`, `halt_us` and `expiry_us` mapped onto one calibrated clock. Retain interruptions with the same ID and `interrupted` set to true. Preserve the original instrument recordings and alignment calculation for independent review. A software state transition, GPIO edge or simulator response alone cannot establish mechanical halt.

If each edge differs from its true time by at most e, subtracting two edge times can introduce up to 2e of error by the triangle inequality. The sample checks require revoke − deadline + 2e ≤ 5,000 µs, halt − revoke + 2e ≤ 3,000 µs and expiry − halt − 2e ≥ 0. Report all outliers and missing trials. A finite sample cannot prove a worst-case bound. The tool never tunes the supervisor, operates equipment or authorizes a device. Authenticity, motion criteria and coverage of operating conditions require independent review.

## Engineer crossover

Follow the [study protocol](lease-protocol.md). Obtain informed consent before enrollment. Record anonymous alphanumeric IDs and retain withdrawals under the agreed consent terms. The public lab randomizes each session independently. A balanced study requires coordinator-controlled balanced assignment before exposure. Do not discard responses to force balance.

For each completed [blind review](https://prohle.github.io/surggate-rt/lease-lab.html), save the export under its anonymous ID with extension .json. Have a reviewer blinded to the presentation format assess the written rationale against a predefined rubric. Require evidence identifying the failure or explaining ambiguity, an age versus deadline comparison where available and a supported decision.

Create manifest.json with a `participants` array. Each enrolled record needs `id`, `consent` and `independent` booleans for the latter two fields. Mark incomplete attempts with `interrupted` set to true. Completed records need a `justified` array of ten reviewer booleans in answer order. Keep identifying data and signed consents separate.

Run `python3 evaluation/external_review.py study /path/to/study`. It checks case coverage, assignments and duplicates, rescores from responses, reports incomplete counts and shows participant-level timeline minus log differences. Counts are out of five per arm. Negative time differences indicate faster timeline decisions. Retain inaccurate answers and false releases. The tool reports order imbalance and does not establish a causal benefit or verify participant identity.
