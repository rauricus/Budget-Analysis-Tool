---
name: import-new-month
argument-hint: "[dataset] Dataset name or path (e.g. 'private/2026') to work on."
description: Import a new month of bookings into a dataset end to end - categorize, clear parser and rule warnings, answer the doctor's review questions, regenerate the reports and bring the dataset's notes up to date.
user-invocable: true
disable-model-invocation: false
---

## Skill: Import a new month

In this skill, you will take a new CSV export that was put into a dataset's `input/` folder and
bring the dataset to a clean state: every booking parsed and categorized, every review
question of the doctor answered, all generated files current. The two warning skills handle
exactly one warning per run; this one is the loop around them and covers what they do not:
the doctor, overrides for one-off cases, `reviewed_until`, and the reports.

Prerequisites:

- Follow AGENTS.md and read README.md, in particular the sections on the doctor, notes and
  review questions, and splits.
- Run from the repository root. Never run the pipeline on `data/example` for this; work on the
  dataset the user names. Copy it to a scratch directory first if the goal is only to look.
- Read the dataset's own notes, if it has any (a status or budget document next to the rules).
  They say which bookings to expect this month and which conventions apply.

1. **Doctor first**: Run `uv run python doctor.py [dataset]`. It writes nothing. Check that it
   sees the new input: `Transactions missing from output/` and `Input months missing from
   metadata/months.json` should list the new month. If the new file overlaps an existing one
   (the same booking in two files), stop and ask the user; the doctor reports it under `Input`.
2. **Categorize**: Run `uv run python categorize_transactions.py [dataset] --debug` on the whole
   dataset, not with `--input-file`: a run with `--input-file` rewrites `metadata/months.json`
   with that file's months only.
3. **Parser warnings first**: If the output has `Row N: Notification text could not be parsed`,
   follow `handle-no-notification-parser-warnings` for the first one, then return to step 2.
   Order matters: rule warnings only make sense once everything parses.
4. **Rule warnings**: For each `No matching rule` warning, follow `fix-uncategorized-transactions`
   or `update-rules-to-categorise-additional-entry` (they also decide base versus dataset
   rule), then return to step 2. Prefer extending an existing rule over a new one, and a rule
   over an override whenever the case will recur. Group warnings of the same kind (the same
   merchant three times) in one rule, but never mix kinds in one change. Ask the user when the
   category or the target rule set is ambiguous.
5. **Overrides for one-off cases**: Use a `transaction_overrides.json` entry in the top-level
   dataset for a single booking no rule should express, such as an expense that belongs to a trip
   or a purchase that is part of a larger one. Always set `_note` (the reason, and a pointer to
   the first entry for related bookings) and `_row` (the raw input line, so the remap helper can
   follow the ID). A `split` override replaces a rule's whole split, so it repeats the fixed
   parts. Never edit the registry or an input file.
6. **Review questions**: Run the doctor again and work through `To review`, one rule at a time:
   - Answer from the data only where the data decides. Otherwise ask the user; a review question
     exists because the transaction text cannot answer it.
   - If the answer is "as the rule says", move that rule's `reviewed_until` to the last day of
     the imported month. If the answer is an amount (a cost share), add it to the rule's
     `amounts`. If it deviates, add an override (step 5) and move `reviewed_until`.
   - Never move `reviewed_until` of a rule with open items you have not resolved, and never
     of a rule the doctor did not list.
7. **Check expectations**: Compare the import with what the dataset's notes said to expect
   (counter-bookings, one-off items, standing orders that ended). Report what is missing or
   unexpected instead of guessing; a counter-booking that has not arrived yet is a note to keep,
   not something to fabricate.
8. **Regenerate**: Rerun `uv run python categorize_transactions.py [dataset]` and then
   `uv run python analyze_by_category.py [dataset]`. If a rule key was renamed or a shared rule
   changed, rerun every dataset that uses it, because keys are stored in the exports. With a
   `budget.json`, run `uv run python budget_report.py [dataset]` (or with `--budget FILE`) and
   look at the new month's variances.
9. **Verify**: `doctor.py` must show no `Transactions missing`, no `Uncategorized` and no
   `To review`, apart from items you reported as deliberately open. `uv run pytest -q` must pass
   if anything under `src/`, `tests/` or `data/reference` changed.
10. **Notes and hand-over**: Bring the dataset's notes up to date (status, open items, budget
    figures the report changed) and remove entries that no longer hold. Keep CHF figures out of
    committed public documents. Do not commit unless the user asks; show the commit message
    first. A private dataset is its own Git repository, so commit there and never add its files
    to the public one.

Traps:

- Fixing one dataset's rule can change the exports of another year; the doctor flags stale
  output, so check each dataset that includes the same shared rules.
- A new rule that lost its last filter keeps matching on priority alone. Check what a rule
  matches after editing it with `explain_rule_match.py [dataset] --line-number N`.
- Ties between equal priorities are resolved by load order; raise the priority or add an
  `exclude_keywords` entry instead of relying on file placement.
