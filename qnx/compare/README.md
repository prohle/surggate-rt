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
