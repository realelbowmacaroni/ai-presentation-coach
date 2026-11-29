owner: maintainer
state: paused
task: PR #1 open (docs/mvp-decisions-and-plain-summary) with clean modular docs restructure, plain-English walkthrough, MVP real-speaker testing vs. thesis validation split, TODO-01 free NCA+TIP decision, plagiarism-safe references ledger, and verified smoke-test batch; awaiting owner review
updated: 2026-11-29T17:30:15+08:00
session: public-redacted
resume-after: none
active-worktree: none

# Project Status — AI Presentation Coach

## Owner Requests
- OR-1 (2026-11-29, repo): "also upload it to this repository, root repo should consist of docs/ and app/ (unless you want to suggest a better architecture or folder layout for this repo): README should include diagrams and shi, use gh and git https://github.com/realelbowmacaroni/ai-presentation-coach" — done
- OR-2 (2026-11-29, security/privacy): "preferably dont put credentials like user directories or specific session ids, this is a public repo. anything that writes literally any sort of digital footprint (pc names, directories, and other things that arent linked in the github repo directly) are strictly forbidden. please remove it from git history" — done (orphan history rewrite pushed, repo-local GitHub noreply author configured, zero-footprint policy added to `AGENTS.md`, pre-push history audit passed)
- OR-3 (2026-11-29, scope): "actually, dont build the app yet, i didnt sign off the architecture" / "i just need documentation. soon, i will add a collab-lock system similar to what is in kaf-meal-prep (if you remember)" — done (`app/` kept as placeholder `app/README.md` only; zero application code built)
- OR-4 (2026-11-29, docs): Keep `docs/architecture/interactive-explorer.html` (and `docs/index.html`) strictly as a minimal-maintenance static snapshot; treat Markdown docs with GitHub-rendered Mermaid diagrams as the single source of truth, and do not spend agent tokens updating the HTML explorer unless explicitly asked — done (codified in `AGENTS.md`)
- OR-5 (2026-11-29, `TODO-01` rubric): "i dont think we have enough time to get written permission, so MVP should use to the free fallback, then consider PSCR for future updates if we ever want to use this as thesis or capstone." — done (MVP set to free NCA Competent Speaker + TIP nonverbal items; PSCR/PSCR+ deferred to future thesis/capstone)
- OR-6 (2026-11-29, docs): Add plain-English walkthrough of all 6 diagrams ("One PDF Uploaded Once" Track A vs Track B clarity), document slides-in-video (no PDF) and greenscreen/PiP corner webcam framing rules, and add a small curated batch of verified YouTube smoke-test videos — done (PR #1)
- OR-7 (2026-11-29, validation scope): Distinguish real-speaker testing (doable for MVP) from having professionals grade outputs (`V1–V5` / Instructor Session — deferred to future thesis/capstone; MVP ships honestly labeled `M2` with zero composite grade) — done (PR #1)
- OR-8 (2026-11-29, docs organization): "restructure the whole thing if you have to, we cant just keep adding and adding things and hope it sticks. we gotta stay organized, keep things easy to understand, straightforward, and concise, while also keeping citations and references to avoid plagiarism considering this has research in it" — done (PR #1 modular restructure + dedicated `docs/research/references.md`)

## TODO

### Documentation Bootstrap & Restructure (PR #1)
- [x] Initial clean documentation bootstrap on `main` (`c38a133`, `656cdc6`)
- [x] Restructure documentation into clean single-responsibility Markdown files (`README.md`, `docs/architecture/system-flow.md`, `docs/architecture/grading-and-data.md`, `docs/architecture/diagrams.md` index, `docs/research/references.md`, `docs/specs/blockers.md`, `docs/specs/test-videos.md`) while preserving all empirical citations and keeping `interactive-explorer.html` untouched — PR #1 (`docs/mvp-decisions-and-plain-summary`)

### Next Up (MVP Fast Track — Owner-Gated)
- [ ] Review & merge PR #1 into `main` (needs owner)
- [ ] Add owner's planned collab-lock workflow system (needs owner)
- [ ] Sign off on architecture & folder layout before starting `app/` implementation (needs owner)
- [ ] `TODO-05` (MVP scope): Pick a legally usable verbatim ASR engine (verify CrisperWhisper 2.0 commercial license vs alternative local/API option; stock Whisper hard-blocked `M3`) and run a quick DIY count check on 2–3 unedited real-speaker clips
- [ ] `TODO-02` (needs owner): Finalize short plain-English consent copy (egress disclosure, Metrics-Only toggle, auto-delete)
- [ ] `TODO-01` (lightweight MVP check): Confirm NCA Competent Speaker adaptation terms

### Deferred to Future / Thesis / Capstone
- [ ] Formal professional rater validation (`V1–V5`, 30 talks × 3 raters, Instructor Session, `M2 → M1` promotion, `TODO-03`/`TODO-04`/`TODO-08`/`TODO-09`)
- [ ] Full 150–400 filler / 20–30 speaker benchmark incl. Filipino English (`TODO-05` full / `TODO-17`)
- [ ] Written permission for PSCR / PSCR+ (`TODO-01` future)

## Decided Without the Owner
- Kept `docs/architecture/diagrams.md` as a tiny 13-line index linking to `system-flow.md` and `grading-and-data.md` so the static links inside the frozen `interactive-explorer.html` and `docs/index.html` snapshot continue working without spending tokens editing the HTML files.

## Audit Trail
- 2026-11-29T16:43:27+08:00 — Completed initial documentation bootstrap on `main` (`c38a133`, `656cdc6`).
- 2026-11-29T17:30:15+08:00 — Restructured Markdown docs on `docs/mvp-decisions-and-plain-summary` (PR #1) into clean modular single-responsibility files (`README.md`, `system-flow.md`, `grading-and-data.md`, `references.md`, `blockers.md`, `test-videos.md`), preserving all citations and zero digital footprint while leaving `interactive-explorer.html` untouched.
