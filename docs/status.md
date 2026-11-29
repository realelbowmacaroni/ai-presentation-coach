owner: maintainer
state: handed-off
task: Documentation bootstrap complete; awaiting owner architecture sign-off, collab-lock setup, and P0 blocker resolution
updated: 2026-11-29T16:43:27+08:00
session: public-redacted
resume-after: none
active-worktree: none

# Project Status â€” AI Presentation Coach

## Owner Requests
- OR-1 (2026-11-29, repo): "also upload it to this repository, root repo should consist of docs/ and app/ (unless you want to suggest a better architecture or folder layout for this repo): README should include diagrams and shi, use gh and git https://github.com/realelbowmacaroni/ai-presentation-coach" â€” done
- OR-2 (2026-11-29, security/privacy): "preferably dont put credentials like user directories or specific session ids, this is a public repo. anything that writes literally any sort of digital footprint (pc names, directories, and other things that arent linked in the github repo directly) are strictly forbidden. please remove it from git history" â€” done (orphan history rewrite pushed, repo-local GitHub noreply author configured, zero-footprint policy added to `AGENTS.md`, pre-push history audit passed)
- OR-3 (2026-11-29, scope): "actually, dont build the app yet, i didnt sign off the architecture" / "i just need documentation. soon, i will add a collab-lock system similar to what is in kaf-meal-prep (if you remember)" â€” done (`app/` kept as placeholder `app/README.md` only; zero application code built)
- OR-4 (2026-11-29, docs): Keep `docs/architecture/interactive-explorer.html` (and `docs/index.html`) strictly as a minimal-maintenance static snapshot; treat Markdown docs (`README.md`, `docs/architecture/diagrams.md`, `docs/specs/`) with GitHub-rendered Mermaid diagrams as the single source of truth, and do not spend agent tokens updating the HTML explorer unless explicitly asked â€” done (codified in `AGENTS.md`)

## TODO

### Session 1: Documentation Bootstrap & Architecture Upload
- [x] Upload audited 6-diagram Mermaid architecture reference (`docs/architecture/diagrams.md`), P0 blocker tracker (`docs/specs/p0-blockers.md`), specs index (`docs/specs/README.md`), placeholder `app/README.md`, and diagram-rich `README.md` (`c38a133`)
- [x] Port Interactive 4-Tab Architecture & Grading Explorer as a standalone static snapshot (`docs/architecture/interactive-explorer.html` + `docs/index.html`) with native light/dark theme tokens and verify locally (`c38a133`)
- [x] Run independent link, Mermaid, JS syntax, and zero-footprint audits across all tracked files and commit history (`c38a133`)
- [x] Push to `realelbowmacaroni/ai-presentation-coach`, update GitHub repo description, and clean up temporary branches/worktrees

### Next Up (Needs Owner / Future Sessions)
- [ ] Add owner's planned collab-lock workflow system (needs owner)
- [ ] Review and sign off on architecture & folder layout before starting `app/` implementation (needs owner)
- [ ] `TODO-05` (P0 Blocker): Benchmark local verbatim ASR (verify CrisperWhisper 2.0 commercial license; v1 is CC-BY-NC) vs commercial filler-flag API on 150â€“400 hand-labeled fillers across 20â€“30 speakers incl. Filipino English (precision + recall)
- [ ] `TODO-01` (P0 Blocker, needs owner): Confirm written permission for PSCR / PSCR+ (Â© Lisa Schreiber) or switch to NCA Competent Speaker (8 items) + TIP (nonverbal items 10â€“15) fallback
- [ ] `TODO-02` (P0 Blocker, needs owner): Finalize consent copy disclosing optional third-party LLM/ASR egress and default raw-media deletion
- [ ] `TODO-03` / `TODO-04` (Instructor Gates, needs owner): Confirm `M2 -> M1` precision gate (proposed Â±10% on 8/10 clips; always report `ICC(2,k)` + quadratic-weighted Îº) and whether mature `M2` metrics preview under Measured or remain under Experimental until `V1` passes

## Decided Without the Owner
- Kept root directories strictly `docs/` and `app/` per OR-1, with `app/README.md` as a documentation-only placeholder outlining the proposed internal layout (`backend/`, `frontend/`, `config/`, `eval/`) pending architecture sign-off.
- Added standalone light/dark CSS theme tokens and public Tailwind CDN to the `interactive-explorer.html` static snapshot so it renders outside local tooling without broken variables.

## Audit Trail
- 2026-11-29T16:43:27+08:00 â€” Completed documentation-only bootstrap (`c38a133`), verified 55 relative Markdown links, 9 Mermaid blocks, inline HTML scripts, local browser rendering (light/dark, desktop/mobile), and zero digital footprint across all files and git history. Merged to `main`, pushed to `origin/main`, updated GitHub repository description, and cleaned up temporary worktrees.
