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
2. **Run the report**: `uv run python budget_report.py [dataset] [--budget FILE] [--month YYYY-MM]`.
   Without `--month` it reports the dataset's last month. Save the console output of both tools as
   text files in `<run_dir>/review-YYYY-MM-DD/werkzeuge/` (today's date). On `data/example`,
   write that folder to a scratch directory instead: the example dataset is committed.
3. **Read it in print order**: the availability block (income, reserves, freely distributable,
   budgeted, unallocated), income by source, group totals with consumption and savings rate,
   reserves (pot and year), then the per-category lines. The month alone swings with bonus
   months, yearly bills and reserves that accrue linearly; the cumulated columns decide.
4. **Classify each notable deviation**. Notable means a cumulated deviation above 10 % of the
   cumulated target and above 100, unless the user names another threshold. Each one is:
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

- Every figure comes from the tool output or the categorized CSVs. A derived number (run rate,
  amount per remaining month) is marked as derived and shows its inputs.
- Never edit a budget file, rule or override, and never move a review date. This skill proposes.
- A dataset's `review-*` folder belongs to that dataset's repository. Keep CHF figures and
  payees out of committed public documents.
