# SurgGate-RT release plan

Target Robotics & Medical, the Grand Prize and the QNX-specific technology bonus. Submit the codelab link too. The [rules](https://qnx.devpost.com/rules) give implementation, design, impact and innovation equal weight. Implementation breaks the first tie. Deadline is December 15, 2026 at 2 pm Eastern. No ranking or prize is assured.

## Engineering and evidence

- [x] Consolidate 6fd6766 into main and preserve existing work. The original private remote pointed at 0efdfc3. Keep the [prior audit](evidence/audit-6fd6766/AUDIT.md) separate from new measurements.
- [ ] Require control-loop progress for heartbeat pulses. Demonstrate input silence, a loop stall, a process freeze and a crash from confirmed RUN. Require ESTOP, a changed PID for restarts and two holds before rearming. Distinguish the 30 ms heartbeat threshold from measured stop latency, the 30 ms held-point argument and the 200 ms input timeout.
- [ ] Verify qcc build, thread priorities, resource managers, fault events in a fresh kernel trace, replay and checksums on QNX 8.0 QEMU. Record the tested revision. Reproduce from a clean checkout.
- [ ] Compare prediction on and off with identical scripted inputs. Show both clearance and forecast error. Disclose the single model, synthetic axis, discrete commands and absence of clinical validation.
- [ ] Repair guest launch and SSH reproducibility without bypassing host verification. Teach the setup and fault diagnosis in a portable codelab.
- [ ] Lead with one live dashboard. Show proposed versus corrected commands, inflation, independent supervisor status, and recovery. Make offline and stopped states distinct. Test in a browser.
- [ ] Replace outdated submission copy, prioritize target evidence over Windows results and record a public-ready demonstration under three minutes. Explain the engineering use case and the QNX mechanisms.

## Release gates

- [ ] Review the final repository and evidence for personal data, asset rights and licensing. Verify MIT detection, public anonymous clone and CI on the final remote revision.
- [ ] Entrant confirms legal eligibility, original work, team details, permissions and registration. Entrant controls the switch to public before submission.
- [ ] Publish and verify a public YouTube link, submit the repository, English description, category and codelab URL on Devpost. Check playback and every link logged out before the deadline.
