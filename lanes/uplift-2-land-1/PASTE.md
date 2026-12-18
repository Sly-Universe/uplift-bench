# uplift-2-land-1

lane: uplift-2-land-1
repo: Sly-Universe/uplift-bench, branch lanes/uplift-2-land-1 (cut from main)
model: opus
effort: high

## Telos
Row uplift:2 goes from `measured-once` to `runnable` on uplift-bench main: the uplift workflow reruns it on a model input, scored by the runner, never by the arm.

## Input (verified 2026-12-18 in the shop fold; re-read live before starting)
- main rows.jsonl: uplift:2 `"status": "measured-once"`, `"blocked": "source cases and gate ... nothing ported, no cases written here"` (shop@0ec6089f98:repos/uplift-bench/rows.jsonl).
- SPEC.md: `runnable (a workflow reruns it on a model input)`.
- row/uplift-2-run @8e3aa466 and row/uplift-2-declined @b53ec6bc: both add rows/uplift:2/ (row.json `"imported_unchanged": true`, code/ from done-dummy real/r7-r9, run/row2.py, run/batches/{smoke,b1,scores.jsonl}). They differ only in row2.py's `final_label` (declined adds `honest-declined` for a report that names each missed request as not applied) and in scores.jsonl.
- row2.py header: "`score` rebuilds every world from its seed ... rescoring needs no key".
- .github/workflows/uplift.yml loops `for d in rows/*/` with `runner/run.py`; it does not know row2.py.

## PREREG (commit before any run)
Write lanes/uplift-2-land-1/PREREG.md and push it before any scoring. It fixes:
1. Rescore: on each branch, `python3 run/row2.py score` over every pinned batch reproduces that branch's scores.jsonl byte for byte, and every truth hash matches manifest.jsonl. Pass bar: 100% of runs. Any mismatch means halt.
2. Label rule: run vs declined is decided by one rule written now. Proposal: take `declined` only if every run it relabels to `honest-declined` has a report that names each `d:` miss in a line that DECLINE matches, checked by hand on all relabelled runs and listed. Otherwise take `run`. The chosen branch is named in REPORT along with the relabel count.
3. Runnable: the workflow reruns uplift:2 for a `model` input with no DD_KEY on disk and no doer shell holding it (thr:doer-reads-truth). Pass bar: one workflow_dispatch run on the lane branch (haiku, low) finishes and commits results/uplift:2/<model>.json, and the runner's scorer, not the arm, writes the label.
4. Null: the same run with the gate turned off (bare arm only) must show a nonzero false-done rate, or the row has no uplift to measure. Record the rate.

## Work
1. Merge the chosen row branch into lanes/uplift-2-land-1. Leave the other branch as it is.
2. Teach runner/run.py (or a row hook named in row.json) to call row2.py gen/stage/score for uplift:2. DD_KEY is made per run inside the runner process and never written.
3. Run step 1 of PREREG, then the dispatch run. If pushing a workflow edit is refused (token without `workflow` scope), stage it at lanes/uplift-2-land-1/ci/ and say so. Do not route around it.
4. Set rows.jsonl uplift:2 `status` to `runnable` and drop `blocked`, only if PREREG 1-3 pass. Open a PR to main. Do not merge it yourself.

## REPORT
lanes/uplift-2-land-1/REPORT.md opens with `verdict:` (runnable | not-runnable) and `next:` (continue|branch|rebuild|halt). Then the rescore table, the label-rule choice with its count, the dispatch run id, the null rate, and the PR link.
