Launch: claude --model sonnet --effort high --remote-control uplift-1

Paste:

Repos: Sly-Universe/uplift-bench (write), Sly-Universe/done-dummy, Sly-Universe/seat-bench (read).
Read uplift-bench SPEC.md and rows.jsonl.
Goal: make uplift:1 and uplift:2 status runnable. For each, port the task cases and the gate from its source into uplift-bench rows/<id>/, and add one workflow uplift.yml with inputs model and effort that runs both arms on that model and writes bare and shop failure rates to results/<id>/<model>.json from the runner.
The scorer must not see which arm produced an output (inv:arm-blind). If the source cases were written by the same session that built the gate, say so in the row as a hole; do not rewrite them yourself.
Run the workflow on haiku, sonnet and opus. Report run ids and the six rate pairs. A row is runnable only when a runner run produced its numbers.
No comments in code. Commit messages are ids and hashes only. Do not merge to other repos, open PRs elsewhere, or edit rulesets.
