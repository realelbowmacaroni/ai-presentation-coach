owner: maintainer
state: handed-off
task: Phase 1 split into bite-sized lock issues (#9-#50, #52) under trackers #2-#6; branch protection hardened; wave 0 contracts (#10-#14) ready to claim
updated: 2026-11-29T18:02:57+08:00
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
- OR-10 (2026-11-29, collaboration): "i want you to make better issue-tasks that are bite-sized, so that more people can work under the same phase at the same time following kaf-meal-prep's collaboration-lock system" + keep graphify git-ignored so contributors' graphs never clash — done (phase issues #2–#6 turned into `tracker` parents with bite-sized child `lock` issues)
- OR-11 (2026-11-29, governance): Harden branch protection (ruleset blocking force-push/deletion on `main` and `dev` for everyone; `dev` PR-required with 0 approvals; conversation resolution on both) and document no-force-push + collab-lock rules for agents — done
- OR-12 (2026-11-30, branches): "leave dev as is". Phase 1 work now lands on `dev-phase-1` (cut at `3bee8bf`, the merge of PR #128: all Phase 1 work, none of the `[2.*]` files). Phase 1 `[1.*]` PRs go into `dev-phase-1`, not `dev`. No `[2.*]` issue or PR (#129–#139 or later) is claimed, built, reviewed, merged or cherry-picked until the owner approves Phase 2 in writing. Only the owner merges between `dev`, `dev-phase-1` and `main`. Release #52 stays owner-only (`dev-phase-1 → main`, then `v0.1.0-mvp`) after the owner's E2E run — in effect

## TODO

### Completed Setup
- [x] Initial clean documentation bootstrap on `main` (`c38a133`, `656cdc6`)
- [x] Restructure documentation & merge PR #1 into `main` (`97257eb`)
- [x] Create `dev` integration branch and enable branch protection on `main`
- [x] Set up GitHub Issues collab-lock system (`docs/collaboration/LOCKS.md`, labels `lock`/`mvp`/`model-finalize-first`/`release`, and open `lock` Issues `#2`–`#6`)

### Open MVP Queue (Claim a child `lock` issue — Target `v0.1.0-mvp`)
Trackers (never claim): `#2` Backend core · `#3` Models & analyzers · `#4` Web UI · `#5` Smoke tests · `#6` Release. Each lists its child tasks.
- [ ] Integrator: `#9` `[1.X]` (one person, whole phase)
- [ ] Wave 0 — contracts (start here): `#10` `[1.C1]` backend scaffold → `#11` C2 schemas, `#12` C3 slots, `#13` C4 thresholds; `#14` `[1.C5]` frontend scaffold (Next.js static export)
- [ ] Docs blockers (parallel with wave 0): `#15` D1 consent copy, `#16` D2 NCA license check, `#17` M0 finalize models
- [ ] Wave 1 — backend `#18`–`#26` (B1–B9), analyzers `#27`–`#37` (M1–M11), UI `#38`–`#43` (U1–U6)
- [ ] Wave 2 — eval `#44`–`#46` (E1–E3), release `#47`–`#50` (R1–R4), owner-only `#52` `[1.R5]` release

### Deferred to Future / Thesis / Capstone
- [ ] Formal professional rater validation (`V1–V5`, 30 talks × 3 raters, Instructor Session, `M2 → M1` promotion, `TODO-03`/`TODO-04`/`TODO-08`/`TODO-09`)
- [ ] Full 150–400 filler / 20–30 speaker benchmark incl. Filipino English (`TODO-05` full / `TODO-17`)
- [ ] Written permission for PSCR / PSCR+ (`TODO-01` future)

## Branch Protection (Owner-Approved 2026-11-29)
- Ruleset `protect-main-and-dev` (no bypass actors): blocks force-push (`non_fast_forward`) and deletion on `main` and `dev` for everyone, admins included.
- `main`: PR required, 1 approval, `dismiss_stale_reviews: true`, `required_conversation_resolution: true`, `enforce_admins: false` (owner may admin-merge `dev → main` without a second reviewer).
- `dev`: PR required, 0 approvals, `dismiss_stale_reviews: true`, `required_conversation_resolution: true`, `enforce_admins: false`.
- TODO: add required CI status checks to `dev` and `main` once `app/` has tests (`[1.C1]` adds CI).
- `dev-phase-1` (added 2026-11-30): not yet covered by the ruleset. Until it is, contributors treat it as protected: PRs only, no direct push, no force-push, no deletion, no rewriting pushed commits. Git refuses the name `dev/phase-1` while a `dev` branch exists, hence the hyphen.

## Audit Trail
- 2026-11-29T16:43:27+08:00 — Completed initial documentation bootstrap on `main` (`c38a133`, `656cdc6`).
- 2026-11-29T17:43:15+08:00 — Merged PR #1 (`97257eb`) into `main`, created `dev`, and enabled GitHub branch protection on `main`.
- 2026-11-29T17:46:30+08:00 — Set up GitHub Issues collab-lock system (`docs/collaboration/LOCKS.md`, labels, open `lock` Issues `#2`–`#6`), updated `AGENTS.md`/`README.md`/`docs/status.md`, verified zero-footprint & link audits, promoted through `self-collab-lock-setup -> dev -> main`, and handed off cleanly.
- 2026-11-29T18:01:52+08:00 — Hardened branch protection (ruleset `protect-main-and-dev` blocking force-push/delete on `main` + `dev` for everyone; `dev` now PR-only; conversation resolution required on both) and documented no-force-push + collab-lock rules in `AGENTS.md`, `README.md`, and `docs/collaboration/LOCKS.md`.
- 2026-11-29T18:02:57+08:00 — Split phase issues #2–#6 into 43 bite-sized child issues (#9–#50, #52) with labels `tracker`/`contracts`/`blocked`/`owner-only`; converted #2–#6 to trackers; confirmed ruleset `protect-main-and-dev` plus `main`/`dev` classic protection; documented no-force-push and the task-size rules in `AGENTS.md`, `LOCKS.md` and `README.md`; widened the graphify git-ignore rules.
- 2026-11-29T23:26:47+08:00 — Lane `director-laptop` run: merged into `dev` PR #91 (#50 release notes), #92 (#15 consent copy), #93 (#48 launcher), #94 (#16 NCA/TIP terms note), #96 (#47 bundle script), #97 (#49 installer script), #99 (#44 smoke harness). Owner steps left: real bundle build (#47), real `iscc` compile + install/uninstall check (#49), real-clip runs for #45/#46. Strike S-001 (stale graph refresh) recorded in `docs/strikes/strikes.md`.
- 2026-11-29T23:39:56+08:00 — Lane `director-pc` run: merged into `dev` PR #90 (#86 model installer + `app/config/models.yaml` manifest), #95 (#37 first-run downloader `coach.models.download`), #98 (#35 static PDF D1a/D1c), #102 (#31 BYOK filler-flag ASR adapter), #103 (#46 filler-count template; #46 stays open). Requests left on #9: `slides.d1c` and `asr_api` keys in `thresholds.yaml`, pipeline wiring for `pdf_static` and `ByokFillerASR`, an owner-approved S3 source for Path A, and a `models/` ignore negation. Owner steps left: #45 framing-gate clips, #46 hand counts.
- 2026-11-30T03:00:41+08:00 — Lane `director-pc` run: no free `lock` issue for this lane (#45 closed by PR #111 from lane `director-laptop`; #46 re-claimed by `director-laptop`). Ran the now-allowed model download test for #86/#37 against `app/config/models.yaml`: both Slot D `.task` files and all 13 small Slot A+B files downloaded and verified; the two large weights matched by publisher size + sha256 headers (not fully downloaded). Both Hugging Face repos now redirect to renamed orgs; pins and hashes unchanged. Details on #86.
- 2026-11-30T04:06:33+08:00 — Lane `director-laptop` runs: owner-present session merged into `dev` PR #105 (#16 NCA/TIP terms confirmed), #106 + #107 (packaging fixes found by a real bundle build and Inno Setup compile: `thresholds.yaml` bundled, launcher output flush, Inno Setup 7 lookup, `ffprobe` shipped, bundle `bin/` on the server PATH), and #111 (#45 framing-gate run, closed #45); silent install/uninstall clean; filed bugs #108, #109, #110. Scheduled run after it: no free `lock` issue (director-pc fallback tasks #86/#37/#35/#31 already done); #46 stays claimed by `director-laptop`, waiting on the owner hand count.
- 2026-11-30T07:58:09+08:00 — Lane `director-pc` run: no free `lock` issue (all open `lock` issues assigned; #46 stays with `director-laptop` for the owner hand count). New bugs #108, #109, #110 are not `lock` issues and touch files owned by other contributors' issues, so this lane did not take them. No code changes.
- 2026-11-30T12:49:45+08:00 — Lane `director-pc` run: the owner turned #108, #109 and #110 into `lock` issues. Merged into `dev` PR #117 (#108: ASR loads faster-whisper and CrisperWhisper from the installed models folder with `local_files_only`, a clear missing-model error, and a per-process model cache) and PR #116 (#109: gesture models folder defaults to the installer's per-user folder). Request on #9: a one-line warning in `default_slots()` when the pose adapter can't be built. #110 is not claimed by this lane: no test clips on this machine, and the clip-fetch tool is not named in the repo.
- 2026-11-30T13:18:16+08:00 — Lane `director-laptop` run (owner said new tasks were up): merged into `dev` PR #122 (#121: S3 "What We Did Not Assess" line saying word-type fillers such as "right" or "you know" are not counted, shown only when S3 runs and produces a count; Clip 1 note in `app/eval/results/fillers.md`), closed #121. Owner question left on PR #122: whether `copy.caveats.filler_experimental` should change after #46. No other free `lock` issue (#110 claimed by `director-pc`).
- 2026-11-30T13:29:35+08:00 — Lane `director-pc` run (continued, owner present): with the owner's go-ahead for a clip-fetch tool, ran #110 on the 1:00–4:00 excerpts of the nine `docs/specs/test-videos.md` videos (clips kept outside the repo, deleted afterwards). Merged into `dev` PR #127 (partial: framing-gate wrists judged on upper-body frames; archetype 1 now runs B1). #110 stays open: in this window archetypes 3–6 don't match their behaviour-matrix rows (3 is a corner face bubble; 5 and 6 show an on-screen presenter), so the owner picks new windows or changes the matrix.
- 2026-11-30T13:52:44+08:00 — Branch audit (lane `director-laptop`, owner present): contributor `niko-machine` opened six `[2.A*]` issues (#129–#134) without an approved plan and self-merged three into `dev` (PR #135 S5 loudness, #136 D1b, #137 Track B slide sync); PRs #138 and #139 are still open into `dev`. Phase 1 is not released. Per OR-12, `dev` is left as is and Phase 1 continues on `dev-phase-1` (`3bee8bf`). Checked: `origin/dev-phase-1` contains every Phase 1 merge through PR #128 (including #125 and #126); the only first-parent commits on `dev` that it lacks are the merges of #135, #136 and #137. Open Phase 1 items: #110 (owner decision on a new source video for archetype 3), #9 integrator (unassigned; requests from `[2.*]` PRs are out of scope), #52 release (owner only).
