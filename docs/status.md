owner: maintainer
state: handed-off
task: PR #1 merged, dev branch created, main protected, and GitHub Issues collab-lock system (Issues #2-#6) live; ready for next Director session to implement MVP (app/)
updated: 2026-11-29T17:46:30+08:00
session: public-redacted
resume-after: none
active-worktree: none

# Project Status — AI Presentation Coach

## Owner Requests
- OR-1 (2026-11-29, repo): "also upload it to this repository, root repo should consist of docs/ and app/ (unless you want to suggest a better architecture or folder layout for this repo): README should include diagrams and shi, use gh and git https://github.com/realelbowmacaroni/ai-presentation-coach" — done
- OR-2 (2026-11-29, security/privacy): "preferably dont put credentials like user directories or specific session ids, this is a public repo. anything that writes literally any sort of digital footprint (pc names, directories, and other things that arent linked in the github repo directly) are strictly forbidden. please remove it from git history" — done
- OR-3 (2026-11-29, scope): "actually, dont build the app yet, i didnt sign off the architecture" / "i just need documentation. soon, i will add a collab-lock system similar to what is in kaf-meal-prep (if you remember)" — done
- OR-4 (2026-11-29, docs): Keep `docs/architecture/interactive-explorer.html` (and `docs/index.html`) strictly as a minimal-maintenance static snapshot; treat Markdown docs with GitHub-rendered Mermaid diagrams as the single source of truth, and do not spend agent tokens updating the HTML explorer unless explicitly asked — done
- OR-5 (2026-11-29, `TODO-01` rubric): "i dont think we have enough time to get written permission, so MVP should use to the free fallback, then consider PSCR for future updates if we ever want to use this as thesis or capstone." — done
- OR-6 (2026-11-29, docs): Add plain-English walkthrough of all 6 diagrams ("One PDF Uploaded Once" Track A vs Track B clarity), document slides-in-video (no PDF) and greenscreen/PiP corner webcam framing rules, and add a small curated batch of verified YouTube smoke-test videos — done
- OR-7 (2026-11-29, validation scope): Distinguish real-speaker testing (doable for MVP) from having professionals grade outputs (`V1–V5` / Instructor Session — deferred to future thesis/capstone; MVP ships honestly labeled `M2` with zero composite grade) — done
- OR-8 (2026-11-29, docs organization): "restructure the whole thing if you have to, we cant just keep adding and adding things and hope it sticks. we gotta stay organized, keep things easy to understand, straightforward, and concise, while also keeping citations and references to avoid plagiarism considering this has research in it" — done (PR #1 merged `97257eb`)
- OR-9 (2026-11-29, governance & release): Merge PR #1, protect `main` via `gh`, establish `self-* -> dev -> main -> GitHub Release` (BYOK `.exe` installer + app setup), set up GitHub Issues collab-lock system (`docs/collaboration/LOCKS.md` + `lock` issues with model-finalization step on the model implementation issue), and prefer Path B (local verbatim ASR) with Path A (BYOK filler API) fallback — done (zero `app/` code implemented yet; handed off to next Director session)

## TODO

### Completed Setup
- [x] Initial clean documentation bootstrap on `main` (`c38a133`, `656cdc6`)
- [x] Restructure documentation & merge PR #1 into `main` (`97257eb`)
- [x] Create `dev` integration branch and enable branch protection on `main`
- [x] Set up GitHub Issues collab-lock system (`docs/collaboration/LOCKS.md`, labels `lock`/`mvp`/`model-finalize-first`/`release`, and open `lock` Issues `#2`–`#6`)

### Open MVP Queue (Claim via GitHub Issues `lock` — Target `v0.1.0-mvp`)
- [ ] Issue `#2`: Backend Core — FastAPI skeleton, §4.3 SQLite store, YAML config, Two-Axis Gating & UI Privacy Firewall (`Base: dev`)
- [ ] Issue `#3`: Model & Analyzer Implementation — **finalize models first** (Path B local verbatim ASR preferred, Path A BYOK fallback; stock Whisper hard-blocked `M3`), Body Framing Gate, Static PDF, BYOK LLM (`Base: dev`)
- [ ] Issue `#4`: Local Web UI — zero-friction intake, consent, BYOK settings & Evidence-Labeled Practice Profile (`Base: dev`)
- [ ] Issue `#5`: Real-Speaker Smoke Tests (`docs/specs/test-videos.md`) & DIY Filler Count Check (`Base: dev`)
- [ ] Issue `#6`: Windows BYOK `.exe` Installer (Inno Setup + embedded Python + `ffmpeg`) & GitHub Release `v0.1.0-mvp` (`Base: dev`)

### Deferred to Future / Thesis / Capstone
- [ ] Formal professional rater validation (`V1–V5`, 30 talks × 3 raters, Instructor Session, `M2 → M1` promotion, `TODO-03`/`TODO-04`/`TODO-08`/`TODO-09`)
- [ ] Full 150–400 filler / 20–30 speaker benchmark incl. Filipino English (`TODO-05` full / `TODO-17`)
- [ ] Written permission for PSCR / PSCR+ (`TODO-01` future)

## Branch Protection (Owner-Approved 2026-11-29)
- Ruleset `protect-main-and-dev` (no bypass actors): blocks force-push (`non_fast_forward`) and deletion on `main` and `dev` for everyone, admins included.
- `main`: PR required, 1 approval, `dismiss_stale_reviews: true`, `required_conversation_resolution: true`, `enforce_admins: false` (owner may admin-merge `dev → main` without a second reviewer).
- `dev`: PR required, 0 approvals, `dismiss_stale_reviews: true`, `required_conversation_resolution: true`, `enforce_admins: false`.
- TODO: add required CI status checks to `dev` and `main` once `app/` has tests.

## Audit Trail
- 2026-11-29T16:43:27+08:00 — Completed initial documentation bootstrap on `main` (`c38a133`, `656cdc6`).
- 2026-11-29T17:43:15+08:00 — Merged PR #1 (`97257eb`) into `main`, created `dev`, and enabled GitHub branch protection on `main`.
- 2026-11-29T17:46:30+08:00 — Set up GitHub Issues collab-lock system (`docs/collaboration/LOCKS.md`, labels, open `lock` Issues `#2`–`#6`), updated `AGENTS.md`/`README.md`/`docs/status.md`, verified zero-footprint & link audits, promoted through `self-collab-lock-setup -> dev -> main`, and handed off cleanly.
- 2026-11-29T18:01:52+08:00 — Hardened branch protection (ruleset `protect-main-and-dev` blocking force-push/delete on `main` + `dev` for everyone; `dev` now PR-only; conversation resolution required on both) and documented no-force-push + collab-lock rules in `AGENTS.md`, `README.md`, and `docs/collaboration/LOCKS.md`.
