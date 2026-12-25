# Evidence (branch `evidence`, fork Lolzen/nvdriver)

Hardware evidence for the work branches (`wip-rebase4` and its successors). It replaces the hand-written
`WIP_EVIDENCE.md`. Never part of an upstream PR. This branch shares no history with the code branches.

## Layout

| Path | What |
|---|---|
| `evidence/<arch>/<stem>.json` | the verdict of one run: build identity, every test with its verdict, counts |
| `fulllogs/<stem>.zip` | every log of that run (suite.log, results, per-test folders, kernel log, reload log) |
| `legacy/` | the last hand-written evidence file, frozen when this branch started |
| `diag/<arch>/<stem>.tar.gz` | one `nvdiag <n>` case run by the user (no JSON); `diag/<arch>/INDEX.md` says what each shows |

`<arch>` is the chip family from the PCI name (AD102 → `ad10x`, GA104 → `ga10x`). `<stem>` is
`nvrs-suite-<date>_<time>-<RM release>-<build-id[:8]>-<commit[:8]>[-dirty][-stock]` (the GNU build-id of the
loaded module; runs before 2026-12-19 16:00 used the srcversion there, which hashes the C sources only). The zip and the JSON of one
run carry the same stem.

## How a run gets here

`nvsuite` (`wip/nvsuite.py` on `wip-tools`, alias in `wip/aliases`) runs on the user's machine, without any input,
and writes `<stem>.zip` and `<stem>.json`. The user uploads the zip to a session; the session checks it for private
data, commits the zip to `fulllogs/` and the JSON (taken from `evidence.json` in the zip, plus `archive_sha256`) to
`evidence/<arch>/`, and pushes. `nvsuite --publish` does the same from the user's machine (worktree
`~/nvdriver-evidence`, needs GitHub credentials; `nvevidence-push` resends a failed push).
Sessions do not write evidence by hand: they read the JSON files. A session that finds a checker bug does not
change the recorded results; it adds `post_review` (corrections with recorded and re-evaluated verdict, reason,
fixing commit, `verdict_after_review`).

## Reading the JSON (`schema: nvsuite-evidence/1`)

- `category`: always `HW`, a run on the real card (AGENTS.md §1.3). Offline and gate results do not belong here.
- `build`: `rm_release`, `build_id_loaded` (the module that ran) and `build_id_repo_build`, `srcversion_*`,
  `commit`, `commit_subject`, `branch`, `worktree_dirty` with `dirty_files`, `kernel`, `gpu`, `arch`. A result
  counts for a code state only when `build_id_loaded` is the build of that state and `worktree_dirty` is false.
- `loads`: each Stage 1 load of the run, with its parameters and the srcversion after it.
- `results`: one entry per verdict: `id`, `verdict` (PASS, FAIL, SKIP, INFO, ABORT), `text`, `test`,
  `load_params`, `env`. INFO is a known gap of the build, not a regression.
- `verdict`: PASS when nothing failed or aborted. `aborted`: the reason the run stopped (D-state task, oops taint).
- `archive` / `archive_sha256`: the zip in `fulllogs/` and its hash.

## Privacy

Before anything is packed, GPU UUIDs, MAC addresses, serial numbers, the host name and the home path are masked in
every text file, and the kernel log is cut to the run (before the start marker only driver lines). No screenshot
is written (the greeter check samples the root window in memory).
