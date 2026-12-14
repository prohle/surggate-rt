> **Archived before the ModularCirc revision.** See [current submission and demo](../SUBMISSION.md) and [reproduction instructions](../README.md). Earlier measurements do not validate this revision.

# SurgGate-RT — Execution & Submission Schedule

**Hard Submission Deadline:** **2026-12-15 2:00 pm EST** (**11:00 am PST**)  
**Judging Window:** **2027-01-15 10:00 am EST – 2027-01-29 5:00 pm EST**  
**Winner Announcement:** On or around **2027-02-04 2:00 pm EST**

---

## Completed Engineering Milestones

| Completed Timestamp (EST) | Deliverable | Verification Artifact |
| :--- | :--- | :--- |
| **2026-12-06 11:30 pm EST** | Official rules verified; deadlines, eligibility gates, and prize stacking ($13,500 USD max cash) documented. | [`docs/rules.md`](rules.md) |
| **2026-12-08 10:00 pm EST** | QNX SDP 8.0 (`qcc -Vgcc_ntox86_64`) + bootable QNX Neutrino 8.0 (`procnto-smp-instr`) QEMU x86_64 image operational. | [`qnx/build.sh`](../qnx/build.sh), [`qnx/scripts/qemu_run.sh`](../qnx/scripts/qemu_run.sh) |
| **2026-12-09 12:30 pm EST** | Dual-target C controller (`surggate_rt.c`), process supervisor (`surggate_supervisor.c`), and 1 kHz periodic wake-up benchmark (`rt_jitter_bench.c`) passing 8/8 live edge cases on QNX 8.0 and Linux. | [`tests/test_edge_cases.py`](../tests/test_edge_cases.py) |
| **2026-12-09 1:25 pm EST** | All three quantitative proofs generated and stored: Proof 1 (`fixture_eval.json`), Proof 2 (20 loaded periodic JSON runs), Proof 3 (`fault_recovery.json` + console excerpt). | [`evidence/`](../evidence/), [`benchmarks/results/`](../benchmarks/results/) |
| **2026-12-09 2:00 pm EST** | Recording-sized 1600×900 workstation (`studio/index.html`, `studio/heart.html`), README figures, QNX `.kev` kernel trace excerpt, 2:50 video script, and Devpost copy completed. | [`README.md`](../README.md), [`docs/demo_script_2m50s.md`](demo_script_2m50s.md), [`docs/devpost_submission.md`](devpost_submission.md) |
| **2026-12-09 4:45 pm EST** | 10/10 Audit Upgrade Suite completed: dual QNX Resource Managers (`/dev/surggate/arm` 62f + `/dev/surggate/actuator` 63f), 10 ms `MsgSendPulse` / 30 ms `SIGEV_PULSE` dead-man watchdog catching `SIGSTOP` freezes (`22.6 ms` ESTOP), `posix_spawn()`, 3-frame verified `RUN` re-arm, quasi-periodic + CBF predictor (`0/1000` intrusions at 72 bpm, 34–42% lower RMSE), untrusted AI TAVR Simplex policy (`cardiac/ai_tavr_planner.py`), 11/11 live QNX edge cases, refreshed `.kev` trace, and figures `01`–`06`. | [`evidence/`](../evidence/), [`docs/media/`](media/) |

---

## Remaining Pre-Submission Schedule (Working Backwards from Deadline)

| Target Timestamp (EST) | Owner | Action | Gate / Resolution |
| :--- | :--- | :--- | :--- |
| **2026-12-13 6:00 pm EST** | Entrant | Confirm personal eligibility in [`docs/rules.md`](rules.md) and [`SUBMISSION.md`](../SUBMISSION.md): age ≥ 18, resident of non-excluded country, no BlackBerry/QNX/Devpost employment or family conflict. | Resolves `UNVERIFIED` entrant eligibility gate. If ineligible, stop and do not submit. |
| **2026-12-14 6:00 pm EST** | Entrant | Record and upload the **2:50** screen-capture + voiceover video (`1600×900`, 60 fps, no background music, no third-party trademarks) to YouTube as **Public** using [`docs/demo_script_2m50s.md`](demo_script_2m50s.md). | Public YouTube URL plays logged-out in an incognito browser and runs `< 3:00`. |
| **2026-12-15 10:00 am EST** | Entrant | Flip `prohle/surggate-rt` from Private to **Public** (`gh repo edit prohle/surggate-rt --visibility public --accept-visibility-change-consequences`), verify MIT license badge at top of GitHub page, and confirm GitHub Actions CI is green. | Incognito browser check passes for repo URL, README images `01`–`05`, and LICENSE detection. |
| **2026-12-15 11:30 am EST** | Entrant | Paste finalized submission copy from [`docs/devpost_submission.md`](devpost_submission.md) into Devpost, select **Robotics & Medical**, attach YouTube and GitHub URLs, and check every box in [`SUBMISSION.md`](../SUBMISSION.md). | 100% of checkboxes in [`SUBMISSION.md`](../SUBMISSION.md) checked. |
| **2026-12-15 12:00 pm EST** | Entrant | Submit final entry on Devpost (**2 hours buffer** ahead of the **2026-12-15 2:00 pm EST** hard close). | Devpost confirmation receipt received before **2026-12-15 2:00 pm EST**. |
