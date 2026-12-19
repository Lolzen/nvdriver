# Evidence (branch `evidence`, fork Lolzen/nvdriver)

Hardware evidence for the work branches (`wip-rebase4` and its successors). It replaces the hand-written
`WIP_EVIDENCE.md`. Never part of an upstream PR. This branch shares no history with the code branches.

## Layout

| Path | What |
|---|---|
| `evidence/<arch>/<stem>.json` | the verdict of one run: build identity, every test with its verdict, counts |
| `fulllogs/<stem>.zip` | every log of that run (suite.log, results, per-test folders, kernel log, reload log) |
| `legacy/` | the last hand-written evidence file, frozen when this branch started |

`<arch>` is the chip family from the PCI name (AD102 → `ad10x`, GA104 → `ga10x`). `<stem>` is
`nvrs-suite-<date>_<time>-<RM release>-<build-id[:8]>-<commit[:8]>[-dirty][-stock]` (the GNU build-id of the
loaded module; runs before 2026-12-19 16:00 used the srcversion there, which hashes the C sources only). The zip and the JSON of one
run carry the same stem.

## How a run gets here

`nvsuite` (`wip/nvsuite.py` on `wip-tools`, alias in `wip/aliases`) runs on the user's machine, without any input.
At the end it copies the JSON and the zip into the worktree `~/nvdriver-evidence` (branch `evidence`), commits, and
pushes. If the push fails (no credentials in the detached run), `nvevidence-push` sends the waiting commits later.
Sessions do not write evidence by hand any more: they read the JSON files.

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

Before anything is packed, GPU UUIDs, MAC addresses, the host name and the home path are masked in every text
file. Screenshots are not kept (the greeter check deletes its root-window dump after the verdict).
