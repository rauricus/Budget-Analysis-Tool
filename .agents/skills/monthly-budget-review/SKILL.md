---
name: monthly-budget-review
argument-hint: "[dataset] Dataset name or path (e.g. 'private/2026'); optional --budget FILE and --month YYYY-MM."
description: Review a dataset's budget against its actuals - run the budget report, explain the variances, list deadlines and decisions, write the review next to the data, and propose (never apply) changes to the targets.
user-invocable: true
disable-model-invocation: false
---

## Skill: Monthly budget review

In this skill, you will answer the two questions the budget exists for: is consumption covered
by income, and where can discretionary spending shrink. You read what `budget_report.py` and
`doctor.py` report, explain the variances, and leave a written review in the dataset. You
interpret; you do not calculate a budget of your own and you do not change one.

Prerequisites:

- Follow AGENTS.md and read the Budget section of README.md: groups, reserves, the availability
  block and why the cumulated columns decide.
- Run from the repository root. Read the dataset's own notes first (the `_note` fields of its
  budget file and any status or budget document next to it): they say which targets were decided
  and why, and which dates matter.

1. **Gate**: Run `uv run python doctor.py [dataset]`. If it shows stale output, uncategorized
   bookings or open `To review` items, stop and continue with `import-new-month`: a variance
   review on unfinished categorization misleads.
2. **Run the reports** into `<run_dir>/review-YYYY-MM-DD/werkzeuge/` (today's date). On
   `data/example`, write that folder to a scratch directory instead: the example dataset is
   committed.
   - `uv run python budget_report.py [dataset] [--budget FILE] [--month YYYY-MM] --json > budget.json`
   - `uv run python doctor.py [dataset] --json > doctor.json`
   - the same two commands without `--json`, as `budget.txt` and `doctor.txt`, for a human reader.

   Without `--month` the budget report covers the dataset's last month. The JSON layout is
   described in README.md under "Budget report as JSON"; stop if its `schema_version` is not 1.
   Take every figure from the JSON files, never from the text tables.
3. **Read `budget.json` in this order**: `availability` (income, reserves, freely
   distributable, budgeted, unplanned), `income_sources`, `groups` and `consumption` (consumption,
   share of income, savings rate), `reserves` (`pot`, `yearly`), then `lines`. The month alone
   swings with bonus months, yearly bills and reserves that accrue linearly; the `cumulated`
   figures decide.
4. **Classify each notable deviation**. Notable means a line whose `cumulated.variance_pct` is
   beyond ±10 and whose `cumulated.variance` is beyond ±100, unless the user names another
   threshold. Each one is:
   - *timing*: a yearly item, a bonus month, a pot not yet due;
   - *one-off*: name the largest bookings behind it, taken from `output/*.categorized.csv`
     for that category and subcategory, with their `TX-` IDs;
   - *structural*: the run rate differs from the target.
5. **Respect decisions**: a target the notes explain is cited with its reason, not reopened. Only
   new data (a bill, a policy, a changed income) justifies reopening it. Deadlines found in the
   notes go into the list of dates.
6. **Write `review-YYYY-MM-DD/review.md`** in the language of the dataset's notes, with these
   sections:
   - *Summary*: consumption against income, cumulated; consumption as a share of income;
     savings rate; unallocated; a one-paragraph verdict.
   - *Groups*: target, actual and deviation per group, cumulated.
   - *Deviations*: per notable line the figures, the class, the evidence (payees, `TX-` IDs) and
     a proposed action or "none".
   - *Pots*: each reserve with its pot; name the ones that are negative or due soon.
   - *Where discretionary spending can shrink*: discretionary lines over target, ranked, each
     with the monthly amount that would land the year on target (marked as derived).
   - *Dates and open questions*: deadlines from the notes and the decisions only the user can make.
7. **Quarterly check**, in months 3, 6, 9 and 12 or when asked: add a section *Targets*. For each
   line compare the run rate (cumulated actual divided by the months so far, times twelve) with
   the target. Lines more than 10 % off get a proposed new target and a reason. Yearly lines and
   one-offs are excluded from the run rate; say so.
8. **Hand over**: Give a chat summary of at most ten lines (the headline, the three largest
   deviations, the decisions needed) and the path to the file. Ask which proposals to take. Changes
   to the budget file and the budget document then happen in the normal conversation, one line per
   approval. Do not commit unless the user asks; show the commit message first.

Rules:

- Every figure comes from `budget.json`, `doctor.json` or the categorized CSVs. A derived number (run rate,
  amount per remaining month) is marked as derived and shows its inputs.
- Never edit a budget file, rule or override, and never move a review date. This skill proposes.
- A dataset's `review-*` folder belongs to that dataset's repository. Keep CHF figures and
  payees out of committed public documents.
