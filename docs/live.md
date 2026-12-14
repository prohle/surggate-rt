# Command leases in Studio

A stalled controller can leave an old command authorized while its last heartbeat still looks fresh. Studio now asks the QNX supervisor to check the actual returned joints and expire permission on the live TCP path. The simulated actuator has no physical output.

## Reproduce the two runs

With Python 3.11+ from the repository root, check the [release](../evidence/live/release/live-report.json) and [repeat](../evidence/live/repeat/live-report.json) offline.

```sh
python3 evaluation/test_live.py
python3 evaluation/check_live.py evidence/live/release
python3 evaluation/check_live.py evidence/live/repeat
```

For a fresh guest follow [the codelab](codelab.md). Run `QNX_LIVE=1 bash qnx/scripts/run-target.sh` unattended or `bash qnx/scripts/run-target.sh --studio` to open Studio after the same preflight. Keep the unauthenticated fault port isolated. Use `--archive-studio` to reproduce earlier heartbeat-only demonstrations. The controlled three-policy benchmark still uses `QNX_LEASE=1` separately.

Both clean runs used [e33ef0f](https://github.com/prohle/surggate-rt/tree/e33ef0f) on QNX 8.0 x86-64 QEMU. The executable hashes match. Each recorded 536 accepted TCP commands from a [separate host peer](../evaluation/live_peer.py) and 100 from [Studio's own replay](../evaluation/live_studio.py). The peer independently encodes the private frame using Python's standard library and the shared volume CSV. It is project-authored. These runs establish software interoperability only.

| Event | First run, command age at withdrawal | Repeat | First reason recorded |
|---|---:|---:|---|
| Process freeze | 26.286 ms | 26.360 ms | LEASE_EXPIRED |
| Control-loop stall | 26.686 ms | 26.836 ms | LEASE_EXPIRED |

The four horizons were 34 ms. With 8 ms reserved, observed lateness relative to the 26 ms deadline ranged from 0.286 to 0.836 ms. The 5 ms scheduling budget and 3 ms braking interval remain assumptions. The measurements give no worst-case bound. Both runs also checked crash, input silence, off-model coordinates, malformed framing, duplicate timestamps and disconnect. After **each** case, two accepted frames held ESTOP, the third earned RUN and 60 more stayed RUN. A negative write test ran before streaming. The minimum independently reconstructed clearance over the full authorized model horizons was 2.053408 mm in each run, with a required 2.010 mm including uncertainty. This fixed-tip calculation covers the submitted simulated trajectory only.

## Where the decision happens

The build applies [Studio v2](../qnx/studio-v2.patch) and [the live patch](../qnx/live/studio.patch) to temporary copies. A TCP session starts a new source timestamp domain. The private device field is `SG_NAGHAVI:NN` with a zero-padded knot index 00–99. The center must match the synthetic model within 0.000001 mm per coordinate. Duplicate or backward timestamps within the session terminate the stream. An off-model sample gets no lease. The simulator trusts phase and acquisition metadata. It cannot authenticate a sensor or detect a replay across sessions.

The [controller](../qnx/live/client.h) sends a heartbeat and a synchronous MsgSend offer. The [supervisor](../qnx/live/authority.h) checks the sender PID, sequence, monotonic time, center, joints and [recomputed horizon](../qnx/lease/geometry.h). MsgReply returns the grant timestamp and consecutive acceptance count. Resource manager writes can only withdraw permission. A 1 ms requested timer drives deadline checks when the child stops. The deadline is the earlier of heartbeat plus 30 ms and geometric expiry minus 8 ms. Input timeout or rejection may revoke earlier. An expired lease disarms. A lost heartbeat also retires the child.

Use the supervisor STATUS lease object to associate the last withdrawal with its PID and sequence. The displayed current reason can change again at process exit. A controller reply is historical. Guest timestamps measure authority after acceptance and exclude pre-acceptance network delays. The live path uses replay-v1 and a forward envelope up to twice nominal speed. It assumes the model progresses within this envelope between samples. The [paired benchmark](leases.md) supplies the controlled comparison with fixed expiry.

The [offline checker](../evaluation/check_live.py) reads raw packets, replies, snapshots and session logs. It checks the chosen inputs, policy, sequence, grant intervals, modeled clearance, eight fault withdrawals and rearming. It uses a separate Python interval implementation on the logged decimal joints. Logs are sampled observations. They do not capture every transition between snapshots. Hashes detect changed inputs against a trusted checkout and cannot authenticate an arbitrary report.

## Dashboard fault isolation

A [dashboard check before the fix](../evidence/live/pilots/dashboard-before.jsonl) found a race. The HTTP handler closed its socket immediately after requesting a loop stall. The supervisor recorded DISCONNECT before the watchdog could establish loss of progress. The live handler now keeps the socket silent and discards it on resume. The [original preflight reports](https://github.com/prohle/surggate-rt/tree/c6e3496/evidence/live) remain available. They exercised the TCP route without clicking the HTTP fault controls.

After each new preflight we ran `python3 evaluation/dashboard_check.py` against the fresh local Studio server, with no browser client issuing commands. The [first](../evidence/live/release/dashboard.jsonl) and [second](../evidence/live/repeat/dashboard.jsonl) HTTP checks recorded the watchdog as the first withdrawal during freeze and stall at the default planner pose, and INPUT_TIMEOUT during pause. All six resumptions returned ESTOP, ESTOP, RUN. At that pose the watchdog deadline came first. The limiting four-frame TCP test above has a shorter geometric deadline. The reason therefore depends on the active command. These observations identify the controlled injections only.

## Attempts retained

- [First pilot](../evidence/live/pilots/first/) exercised seven modes before per-grant telemetry and duplicate rejection.
- [Interrupted pilot](../evidence/live/pilots/interrupted/) failed the sustained RUN check in the silence recovery. Sequences 104 and 105 had acceptances at 19,458,280 and 19,489,870 µs. This gap exceeded the 25 ms input limit. The recorded ESTOP is consistent with timeout. The pilot cannot apportion delay between host, network and guest. The traceback omits the local workspace prefix.
- [Paced pilot](../evidence/live/pilots/paced/) used scheduled sends instead of sleeping a fixed interval after each reply. The peer now records host send and reply times. Guest diagnostics include input timeout, stream closure, read/write errors and failure sites. The thresholds stayed fixed.
- The pilots were working-tree builds and their hashes differ from the release. Historical missing traces cannot be reconstructed. The [older unresolved failures](leases.md#retained-failures-and-limits) remain open.

## External evidence still needed

The [Arm cross-build](../evidence/live/release/arm.txt) used the release's generated sources and `qcc -Vgcc_ntoaarch64le -O2 -Wall -Wextra -Werror` with `-lsocket -lm`. It proves compilation only. For independent controller validation, record the external implementation and version, input and output captures, build hashes, operator, fault plan, all attempts and observed mismatches. The in-repo peer cannot supply that independence.

[Evidence intake](external-review.md) describes how to review common-clock bench observations and consented crossover exports. No board execution, physical halt, independent controller or measured user benefit is claimed.
