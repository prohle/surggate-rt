# Can I run SurgGate on hardware?

**Ready for a first isolated board experiment.** The QNX processes run in an x86-64 guest and compile for 64-bit Arm. The actuator is a software state machine. We have no physical board run, robot interface qualification or clinical validation.

| Target | Evidence | What remains |
| --- | --- | --- |
| QEMU x86-64, QNX 8.0 | [Fault trials](../evidence/qnx/trials.jsonl) and [paired pose replay](pose-study.md) | These observations describe the guest only. |
| QNX 8.0 AArch64 | [Build and ELF checks](../evidence/arm/build.txt) for the baseline, whole-cycle sphere and capsule | Boot an image, load the programs and repeat the tests on each board. |
| Raspberry Pi 5 (BCM2712) | [QNX board support package](https://www.qnx.com/developers/docs/BSP8.0/com.qnx.doc.bsp.releasenotes/topic/rel_sdp80.bsp.broadcom.rpi5.bcm2712.html) | Candidate for the lab. Review the BSP release limitations before choosing the image. |
| NXP i.MX 8M Plus EVK | [QNX board support package](https://www.qnx.com/developers/docs/BSP8.0/com.qnx.doc.bsp_nxp.i.mx8mp.8.0/topic/release_notes.html) | Candidate for the lab. Check the exact board revision and network driver. |

A board support package (BSP) supplies the OS support for that board. Neither board listing establishes compatibility with a particular tracker, catheter or drive.

## Reproduce the Arm check

From the repository root on a Linux host with QNX SDP 8.0, GNU make, patch, binutils and coreutils, adjust the installation path as needed.

```bash
source ~/qnx800/qnxsdp-env.sh
bash qnx/scripts/check-arm.sh > /tmp/surggate-arm.txt
diff -u evidence/arm/build.txt /tmp/surggate-arm.txt
make -C qnx ARCH=aarch64le qnx
```

The script builds each variant in a separate temporary directory and checks the machine and loader in all nine ELF files. The report lists source hashes and direct library dependencies. A different SDP update can change dependencies. The final make command retains the baseline binaries in `qnx/build/qnx_aarch64le/`. The [automated guest runner](../qnx/scripts/run-target.sh) is for x86-64 QEMU.

The [live lease build](live.md) also cross-compiles for Arm. For that build, use the [phase-tagged frame encoder](../evaluation/live_peer.py), then review [independent evidence requirements](external-review.md).

## First board experiment

1. **Leave motors disconnected.** Boot a matching QNX 8.0 image with TCP/IP, the reported loader and libraries, writable `/tmp` and permissions for process spawning, signals, resource managers, pulses, monotonic timers and FIFO scheduling. Isolate the bench network before launch. TCP 18944 accepts replay inputs. TCP 18950 is an unauthenticated test interface that can interrupt processes. The guest listens on all interfaces.
2. **Check startup.** Copy both programs from the same build to an executable target directory. From that directory run `./surggate_supervisor "$PWD/surggate_rt" 18944 18950`. Verify the controller and watchdog run at FIFO priorities 62 and 63 respectively, and check for `/dev/surggate/arm` and `/dev/surggate/actuator`. Both paths are software endpoints.
3. **Compare identical replay inputs first.** Use [the frame encoder](../cardiac/mcsharry_igtl.py) and [controller layout](../qnx/src/surggate_rt.c). Each private 106-byte frame carries an acquisition timestamp in seconds, XYZ in millimeters, pitch and yaw in degrees, insertion in millimeters, mode flags and requested balloon pressure. An ordinary TRANSFORM packet has different semantics. A tracker adapter would also need clock alignment and calibration into the simulated coordinate frame. The capsule assumes a specific synthetic trajectory.
4. **Record results under load.** Compare decisions on identical inputs, then repeat silence, freeze, loop stall and recovery tests. Capture command age, simulated stop latency, scheduling jitter and rearming. Investigate mismatches before claiming board support. A software stop timestamp cannot measure physical stopping time.

Physical integration remains separate engineering work. It needs a device-specific interface with feedback, an independent physical stop, measured end-to-end stopping behavior under load, and validation of the geometry and failure responses for that device. The simulated clearance calculation cannot establish any of those properties.
