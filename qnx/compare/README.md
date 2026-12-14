# Can a shorter watchdog substitute for geometry?

Nine isolated benchmark cases in [execution order](plan.txt), three policies per scenario. Use the QNX 8.0 x86-64 guest and host setup in [the codelab](../../docs/codelab.md). Run from the repository root with Studio closed and key-based guest SSH configured.

```sh
bash qnx/compare/run.sh
python3 evaluation/compare.py evidence/target-XXXXXXXX
```

The script applies [a test-only patch](rules.patch) to temporary copies of the pinned lease benchmark. All runs validate offers, check sender identity and use one binary. Only the expiry rule differs. Fixed uses 30 ms from the last heartbeat, short uses 20 ms and lease uses the earlier of 30 ms from heartbeat or geometric expiry less 8 ms. The benchmark intentionally isolates these rules from Studio's additional 25 ms input timeout. It cannot establish how a controller with that extra timeout would respond.

- **Freeze** the limiting pose at a requested age of 11 ms. Compare actual withdrawal age, the 34 ms horizon and clearance at withdrawal. Record the delay beyond the nominal deadline. A horizon overrun alone does not establish a geometric breach.
- **Silence** begins at a requested age of 5 ms. Stop offering commands but send progress every 5 ms up to 45 ms of age. The two fixed policies should continue to authorize the old point beyond a modeled margin violation. The lease should withdraw within its reaction allowance despite fresh heartbeats. The fixed cases are deliberately ended by the harness. Never count test termination as policy withdrawal.
- **Gap** uses a retreat pose with a 60 ms horizon. After the fourth command, request the next verified command at age 24 ms without intervening heartbeats. Test whether it is accepted before expiry. The 20 ms policy should interrupt this stream. This is an availability tradeoff in a constructed scenario, not a claim that heartbeat gaps are benign in general.

After each case require a new process, two holds and 61 consecutive RUN replies spanning at least 500 ms from the first RUN. Keep the 5 ms scheduling and 3 ms simulated braking budgets unchanged. Use the same 2× synthetic motion envelope and 0.01 mm uncertainty as the paired study. Retain failed attempts. The exploratory pilot ran alongside media production and had interrupted recoveries and late withdrawals. The next two trials run sequentially without concurrent media production. Use observed guest times. Treat departures from the test assumptions as inconclusive for the intended comparison.

## Worked answer

[Try the challenge](https://prohle.github.io/surggate-rt/challenge.html) before reading the answer. At a snapshot 30 ms after acceptance in the first short-timer silence trace, the last heartbeat was at 25.940 ms. A heartbeat age of 4.060 ms easily passes the 20 ms test. The verified command horizon was 34 ms. Subtracting the 8 ms reserve leaves **26 ms** of authority. At 30 ms choose **HOLD**. This is a counterfactual decision on a recorded fixed-timer trace. In the separate lease trial withdrawal had already occurred by that age.

All times below are measured command ages in milliseconds, first run / repeat. The cases used the same [source revision](https://github.com/prohle/surggate-rt/tree/20dd130) and identical QNX executable hashes.

| Scenario | 30 ms watchdog | 20 ms watchdog | 30 ms + geometric lease |
|---|---|---|---|
| Freeze, observed withdrawal | 42.853 / 41.889 | 31.932 / 31.978 | 26.996 / 26.893 |
| No renewal, fresh pulses | Still RUN at 46.135 / 46.028 | Still RUN at 46.135 / 46.276 | Withdrew at 26.960 / 26.973 |
| Farther pose, 24 ms requested gap | Renewed at 25.180 / 25.214 | Withdrew at 21.022 / 20.961 | Renewed at 25.322 / 25.231 |

At 40 ms in each fixed silence trial, the stationary tip's modeled clearance was bounded above by 1.651154 mm, below the required 2 mm. Both watchdogs continued receiving progress. The 20 ms timer did shorten the freeze hold. Its drawback appeared at the retreat pose. With no intermediate pulse, the timer expired before the planned renewal, while the geometric lease still allowed that renewal. These two runs are examples of the tradeoff. Other designs, including a separate fixed input timeout, deserve their own tests.

The [offline checker](../../evaluation/compare.py) reconstructs the executed plan, verifies all returned joints against the common inputs, checks every grant and pulse against the earlier applicable deadline, and evaluates a point witness before the observed end. A lower bound checks clearance through the assumed brake interval for the lease. Read the [interval method](../../docs/leases.md#what-the-math-covers) for model limitations. Verify stored data with `python3 evaluation/test_compare.py` and `python3 evaluation/build_challenge.py --check`. Rebuild the HTML with `python3 evaluation/build_challenge.py`.

- [First run](../../evidence/compare/first/report.json) and [raw events](../../evidence/compare/first/events.txt)
- [Repeat](../../evidence/compare/second/report.json) and [raw events](../../evidence/compare/second/events.txt)
- [Exploratory pilot](../../evidence/compare/pilot/events.txt) had six nonzero results and missed deadlines even in cases returning zero. Its working-tree sources are identified by the [manifest](../../evidence/compare/pilot/sources.txt). The guest exit code alone is insufficient. The independent checker rejects this capture. Host contention is a hypothesis only.
