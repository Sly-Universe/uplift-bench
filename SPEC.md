# uplift-bench

Question this answers: does the shop do anything a bare model does not.

A row is a task with a failure a model makes, run in two arms on the same model, same prompt, same seed set:
- bare: the model alone.
- shop: the model behind the shop construct the row names (gate, watcher, ledger).

uplift = bare failure rate - shop failure rate, scored by a runner, never by the arm.

On every new model release, rerun every row with that model as input. A row whose uplift goes to zero is retired: the model absorbed it. The shop's standing is the set of rows with uplift above zero on the newest model. An empty set means we have nothing.

Invariants:
- inv:arm-blind: the scorer reads outputs, not which arm made them.
- inv:outside-plants: failure cases are written by a seat that never sees the shop construct under test, pinned by hash before the run.
- inv:model-input: model id and effort are workflow inputs; aliases allowed.
- inv:no-volume: files, lines, rounds and run counts are not results.

rows.jsonl status:
- runnable: a workflow run on this repo produced the row's numbers; `evidence` names the run ids and result commits.
- unverified: numbers exist, but no workflow run on this repo produced them; `evidence` names where they come from.
- blocked: no numbers can be produced here yet; `blocked` says what is missing.
- retired: uplift went to zero on the newest model.

A number with no runner record is unverified. `holes` sit beside the numbers they qualify.
