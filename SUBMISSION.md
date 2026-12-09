# SurgGate-RT — QNX Global Hackathon Submission Checklist

**Deadline:** **2026-12-15 2:00 pm EST** (11:00 am PST)  
**Category:** Robotics & Medical  
**Bonus Target:** Best Use of QNX-specific Technologies ($3,500 USD)  

- [ ] Confirm entrant eligibility (18+, eligible country, no QNX/Devpost conflicts).
- [ ] Flip GitHub repository (`prohle/surggate-rt`, currently Private) to **Public** before submission (`gh repo edit prohle/surggate-rt --visibility public`).
- [x] MIT `LICENSE` at repo root, GitHub Actions CI (`.github/workflows/ci.yml`), and Blender 4.5 Cycles OR render (`docs/media/surggate_or_render.png`).
- [x] Genuine QNX 8.0 C source compiled with `qcc -Vgcc_ntox86_64` (`surggate_rt`, `surggate_supervisor`, `rt_jitter_bench`) and verified live on QNX 8.0 QEMU (`6/6` edge cases + `SIGSEGV`/`SIGKILL` recovery + `1.53 ms` vs. `11.08 ms` loaded benchmark).
- [ ] Record & upload **<3-minute** public YouTube demo video (no third-party trademarks or copyrighted music).
- [ ] Submit Devpost form with explicit QNX-evidence file/function map before **2026-12-15 2:00 pm EST**.
