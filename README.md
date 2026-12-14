# SurgGate-RT | A replayable QNX robotics experiment

What happens when a simulated catheter planner asks for a point too close to a moving target? SurgGate checks the command on a separate C process, recomputes the position after joint conversion, and withholds simulated inflation on correction or loss of verification. A second process supervises the controller on QNX 8.0.

**Robotics & Medical · Research simulator · No hardware or clinical use**

![Windows reference run with inflation inhibited](docs/media/replay.png)

[Watch the Windows walkthrough](docs/media/replay-windows.mp4) · [Mathematical argument](docs/proof.md) · [QNX codelab](docs/codelab.md) · [Submission copy](SUBMISSION.md)

## The experiment

The [ModularCirc Naghavi model](https://github.com/alan-turing-institute/ModularCirc) supplies simulated left-ventricular volume and pressure, aortic pressure and flow. The [bundled cycle](cardiac/naghavi.csv) runs without installing a solver. Our [mapping](cardiac/replay.py) turns volume into motion along a synthetic axis. The planner is a scripted fault generator with hand-set parameters. It does not interpret clinical images.

The host sends one request per simulation step. The gate measures the requested tip against the current center and a 30 ms forecast. It corrects the candidate, solves for joints, then evaluates those joints again. The nominal exclusion distance is 6 mm. A replay-specific allowance of 3.63 mm covers model motion over 30 ms up to double speed under [explicit assumptions](docs/proof.md). Failed checks, fixture-off frames and invalid inputs cannot authorize RUN. Verification requires three consecutive qualifying frames. A separate host-input timeout of 200 ms is checked while waiting for traffic. This timeout is not a 30 ms motion guarantee.

### [Windows reference experiment](evidence/replay-windows.json)

| 30 s of simulation per row | Raw commands below margin | RUN commands below margin | Holds | Lowest sampled RUN clearance | Forecast / hold-last RMS |
|---|---:|---:|---:|---:|---:|
| 1× | 915 / 3,000 | 0 / 2,998 | 2 | 3.750 mm | 0.203 / 0.603 mm |
| 2× | 960 / 3,000 | 0 / 2,998 | 2 | 3.493 mm | 0.178 / 1.145 mm |

MinGW GCC 13.2, Windows x86-64. These are offline TCP regression runs with synthetic timestamps. The minimum covers sampled commands. The separate interval calculation covers the held point under the replay assumptions. Neither establishes real-world catheter clearance, prediction accuracy on another heart, or real-time performance.

## Reproduce

Use Python 3.11+ with its standard library for Studio and the verifier. Run commands at the repository root. Give the verifier exclusive access to the controller. Stop Studio before running scripted experiments.

### QNX 8.0 on QEMU x86_64

Use Ubuntu 24.04 / WSL2, an activated QNX SDP 8.0, qcc variant gcc_ntox86_64, GNU make and a QNX 8.0 x86_64 QEMU image with networking, SSH, scp and root access. The SDK and image are user-supplied. In terminal one run `bash qnx/scripts/qemu_run.sh`. In terminal two run `bash qnx/scripts/verify.sh` and then `python3 studio/server.py`. See the [codelab](docs/codelab.md) for the environment, guest setup and expected observations.

Open [Replay lab](http://127.0.0.1:8790/lab) for the self-contained comparison. The [3D view](http://127.0.0.1:8790/) additionally uses internet-hosted Three.js, OrbitControls and styles. Click **Request collision**, **Request inflation**, then **2× replay**. Inspect the measured center, requested and accepted tips, and separate compute and host round-trip timings. An offline controller clears the lab fields. The projection is schematic. Lines connect points and do not represent catheter curvature.

### Linux baseline

```sh
make -C qnx linux
./qnx/build/linux/surggate_rt_linux 18945 &
python3 -m unittest discover -s tests -v
python3 tests/test_edge_cases.py 18945
python3 evaluation/verify_replay.py 18945 Linux
SURGGATE_EXPECT=Linux SURGGATE_QNX_PORT=18945 python3 studio/server.py
```

### Windows baseline

Use PowerShell and MinGW-w64 with POSIX threads. In one terminal run the first two lines. Run the rest in another terminal.

```powershell
gcc -O2 -Wall -Wextra -Werror qnx/src/surggate_rt.c -o controller.exe -lws2_32 -lpthread -lm
.\controller.exe 18945
python -m unittest discover -s tests -v
python tests/test_edge_cases.py 18945
python evaluation/verify_replay.py 18945 Windows
$env:SURGGATE_EXPECT="Windows"
$env:SURGGATE_QNX_PORT="18945"
python studio/server.py
```

## What to inspect on QNX

- [Controller](qnx/src/surggate_rt.c) requests and checks FIFO 62, serves /dev/surggate/arm, times local processing with ClockCycles, and emits trace markers. It is request-driven. The Studio producer schedules 10 ms host releases independently of browser refresh, counts skipped releases and advances simulation by one fixed step per completed attempt. Host load can slow the replay.
- [Supervisor](qnx/src/surggate_supervisor.c) uses priority 63, posix_spawn, /dev/surggate/actuator, synchronous device writes and a pulse watchdog. A 10 ms heartbeat thread and 5 ms watchdog timer target a 30 ms timeout. Heartbeats monitor process liveness. They do not prove progress of every thread. The demonstration control port can suspend or terminate the guest controller. Use an isolated disposable VM.
- [Private framing](cardiac/mcsharry_igtl.py) uses a TRANSFORM-like 106-byte layout with custom fields and zero CRC. No generic OpenIGTLink interoperability, authentication or data-integrity guarantee. Host and target labels are consistency checks, not attestation.
- The [guest inspection](evidence/qnx_guest_inspect.txt), [kernel trace](evidence/qnx_kernel_trace_excerpt.txt), fault tests, [jitter runs](benchmarks/results) and original 3D visuals predate this branch. They document the prior implementation at or before 0efdfc3. Do not attribute those numbers to this build. The standalone jitter benchmark uses a different workload. No comparative OS speed or WCET claim is made.

[MIT](LICENSE) · [ModularCirc notice](cardiac/ModularCirc-LICENSE)
