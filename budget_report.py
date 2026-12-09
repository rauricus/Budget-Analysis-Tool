#!/usr/bin/env python3
"""
Budget vs. Actual Report

Compares the target values in a dataset's budget.json against the actual
spending in its categorized CSV files, for one month plus the cumulated
period up to that month. Reserves set money aside for known yearly costs
before the rest is distributed over the budget lines, and are tracked as
pots against the transactions they cover.

Usage:
    python budget_report.py <run_dir> [--month YYYY-MM] [--budget FILE]

Example:
    python budget_report.py example
    python budget_report.py example --month 2025-03
    python budget_report.py example --budget budget-2027.json
"""

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Sequence

import pandas as pd

from analyze_by_category import (
    _month_label,
    _resolve_run_directory,
    load_dataset_categorized_csvs,
    load_months_metadata,
    spending_rows,
)

VALID_PERIODS = {"monthly", "yearly"}
ALLOWED_SECTIONS = {"income", "reserves", "budget"}
ALLOWED_INCOME_FIELDS = {"amount", "period", "_note"}
ALLOWED_BUDGET_FIELDS = ALLOWED_INCOME_FIELDS | {"group"}
ALLOWED_RESERVE_FIELDS = ALLOWED_BUDGET_FIELDS | {"category", "subcategory"}
# What a line is for, in report order. The set is fixed so that the consumption
# figure means the same in every dataset: everything except SAVINGS_GROUP.
GROUPS = ("fixed", "essential", "discretionary", "savings")
SAVINGS_GROUP = "savings"
GROUP_LABELS = {
    "fixed": "Fixkosten",
    "essential": "Grundbedarf",
    "discretionary": "Wahlbedarf",
    "savings": "Sparen",
}
# A budget key is a category, or 'Category / Subcategory' for a subcategory
# line. Spaces around the slash keep names like 'Bücher/Filme/Musik' intact.
SUBCATEGORY_SEPARATOR = " / "
# Source key of an income given as one entry: it covers every income row.
ALL_INCOME = ""


@dataclass
class BudgetLine:
    """One budgeted category, compared for a single month and cumulated."""

    category: str
    group: str
    target: float
    actual: float
    ytd_target: float
    ytd_actual: float

    @property
    def variance(self) -> float:
        """Actual minus target; positive means over budget."""
        return self.actual - self.target

    @property
    def variance_pct(self) -> Optional[float]:
        if self.target == 0:
            return None
        return self.variance / self.target * 100

    @property
    def ytd_variance(self) -> float:
        return self.ytd_actual - self.ytd_target

    @property
    def ytd_variance_pct(self) -> Optional[float]:
        if self.ytd_target == 0:
            return None
        return self.ytd_variance / self.ytd_target * 100


@dataclass
class ReserveLine:
    """One reserve: money set aside for a known cost, compared as a pot."""

    name: str
    group: str
    category: str
    subcategory: Optional[str]
    target: float
    actual: float
    ytd_target: float
    ytd_actual: float
    yearly_amount: float

    @property
    def scope(self) -> str:
        """The category, and subcategory if any, whose transactions draw on it."""
        if self.subcategory:
            return f"{self.category} / {self.subcategory}"
        return self.category

    @property
    def balance(self) -> float:
        """What is left in the pot: set aside so far minus spent so far."""
        return self.ytd_target - self.ytd_actual


@dataclass
class IncomeLine:
    """One source of income, compared for a single month and cumulated. A
    source without a plan (*planned* False) has an actual but no target."""

    source: str
    target: float
    actual: float
    ytd_target: float
    ytd_actual: float
    planned: bool = True


@dataclass
class Availability:
    """Planned income, what the reserves and budget lines take from it, and
    what is left. Only computed when the budget declares an income."""

    income_target: float
    ytd_income_target: float
    income_actual: float
    ytd_income_actual: float
    reserved: float
    ytd_reserved: float
    budgeted: float
    ytd_budgeted: float
    sources: list = field(default_factory=list)  # IncomeLine, only for an income by source

    @property
    def free(self) -> float:
        """Income left for the budget lines once the reserves are taken."""
        return self.income_target - self.reserved

    @property
    def ytd_free(self) -> float:
        return self.ytd_income_target - self.ytd_reserved

    @property
    def unplanned(self) -> float:
        """Income no reserve and no budget line claims; negative if over-planned."""
        return self.free - self.budgeted

    @property
    def ytd_unplanned(self) -> float:
        return self.ytd_free - self.ytd_budgeted


@dataclass
class GroupTotal:
    """Reserves and budget lines of one group added up. *group* is None for the
    spending no budget line claims, which has an actual but no target."""

    group: Optional[str]
    target: float
    actual: float
    ytd_target: float
    ytd_actual: float

    @property
    def label(self) -> str:
        return GROUP_LABELS.get(self.group, "Ohne Budgetzeile")


@dataclass
class Totals:
    """Several lines added up, or one measure, in the four report columns."""

    target: float
    actual: float
    ytd_target: float
    ytd_actual: float

    @property
    def variance(self) -> float:
        return self.actual - self.target

    @property
    def ytd_variance(self) -> float:
        return self.ytd_actual - self.ytd_target


@dataclass
class ReserveTotals(Totals):
    """The reserves added up, with what they set aside in a full year."""

    yearly_amount: float = 0.0

    @property
    def balance(self) -> float:
        """What is left in all pots together."""
        return self.ytd_target - self.ytd_actual


@dataclass
class Shares:
    """A percentage in the four report columns; None where its base is zero."""

    target: Optional[float]
    actual: Optional[float]
    ytd_target: Optional[float]
    ytd_actual: Optional[float]


def _columns(item) -> tuple:
    """The four report columns of a line, total or measure, in print order."""
    return (item.target, item.actual, item.ytd_target, item.ytd_actual)


def _add_up(items: list) -> Totals:
    """Column-wise sum of lines, in their order."""
    return Totals(*(sum(column) for column in zip(*map(_columns, items)))) if items else Totals(0.0, 0.0, 0.0, 0.0)


@dataclass
class ConsumptionSummary:
    """Consumption and savings set against the income, column by column: a target
    against the planned income, an actual against the income received."""

    consumption: GroupTotal
    savings: GroupTotal
    income: Totals

    @property
    def income_minus_consumption(self) -> Totals:
        return Totals(*(inc - cons for cons, inc in zip(_columns(self.consumption), _columns(self.income))))

    @property
    def share_of_income(self) -> Shares:
        """Consumption as a percentage of income."""
        return Shares(*(_ratio(cons, inc) for cons, inc in zip(_columns(self.consumption), _columns(self.income))))

    @property
    def savings_rate(self) -> Shares:
        """The savings group as a percentage of income."""
        return Shares(*(_ratio(sav, inc) for sav, inc in zip(_columns(self.savings), _columns(self.income))))


@dataclass
class BudgetComparison:
    """Result of comparing a budget against one month of actuals.

    Every figure a report shows is a field or a property here, so the text report
    and the JSON output render the same numbers and compute none of their own.
    """

    month: str
    lines: list
    unbudgeted: list  # (category, actual, ytd_actual) without a budget line
    without_actuals: list  # budgeted categories that never occur in the data
    reserves: list = field(default_factory=list)
    availability: Optional[Availability] = None
    groups: list = field(default_factory=list)  # GroupTotal, in GROUPS order
    cumulated_months: list = field(default_factory=list)  # the months the cumulated columns cover

    @property
    def line_totals(self) -> Totals:
        return _add_up(self.lines)

    @property
    def reserve_totals(self) -> ReserveTotals:
        return ReserveTotals(
            *_columns(_add_up(self.reserves)),
            yearly_amount=sum(r.yearly_amount for r in self.reserves),
        )

    @property
    def consumption_summary(self) -> Optional[ConsumptionSummary]:
        """Only with an income: without one there is nothing to set consumption against."""
        a = self.availability
        if a is None:
            return None
        return ConsumptionSummary(
            consumption=consumption(self.groups),
            savings=savings(self.groups),
            income=Totals(a.income_target, a.income_actual, a.ytd_income_target, a.ytd_income_actual),
        )


def _validate_entry(entry, label: str, allowed_fields: set, path: Path) -> None:
    """Check the fields every budget entry shares: 'amount', 'period', '_note',
    and 'group' where the entry may carry one (everything but the income)."""
    if not isinstance(entry, dict):
        raise ValueError(
            f"{label} must be an object, got {type(entry).__name__}: {path}"
        )

    unknown_fields = set(entry.keys()) - allowed_fields
    if unknown_fields:
        raise ValueError(
            f"Unknown field(s) {sorted(unknown_fields)} in {label} in {path}. "
            f"Allowed: {sorted(allowed_fields)}"
        )

    amount = entry.get("amount")
    if not isinstance(amount, (int, float)) or isinstance(amount, bool):
        raise ValueError(
            f"'amount' in {label} must be a number in {path}, got {amount!r}."
        )

    period = entry.get("period")
    if period not in VALID_PERIODS:
        raise ValueError(
            f"Invalid 'period' {period!r} in {label} in {path}. "
            f"Allowed: {sorted(VALID_PERIODS)}"
        )

    note = entry.get("_note")
    if note is not None and not isinstance(note, str):
        raise ValueError(f"'_note' in {label} must be a string in {path}.")

    if "group" in allowed_fields and entry.get("group") not in GROUPS:
        raise ValueError(
            f"'group' in {label} must be one of {list(GROUPS)} in {path}, "
            f"got {entry.get('group')!r}."
        )


def _validate_section(raw: dict, section: str, path: Path) -> dict:
    value = raw.get(section, {})
    if not isinstance(value, dict):
        raise ValueError(
            f"'{section}' must be an object, got {type(value).__name__}: {path}"
        )
    return value


def load_budget(budget_path) -> dict:
    """Load and validate a budget.json.

    The document has up to three sections, each optional:
    - 'income': one entry with the planned income, or source -> entry, a
      source keyed like a budget line ('Einkommen / Lohn').
    - 'reserves': name -> entry with 'category' and optional 'subcategory';
      the money is set aside first, and matching transactions draw on it.
    - 'budget': category -> entry, distributing what is left.
    Reserves and budget lines each name their 'group' (see GROUPS).

    Returns the three sections normalized, with 'income' None when absent.
    """
    path = Path(budget_path)
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    if not isinstance(raw, dict):
        raise ValueError(
            f"budget.json must be a JSON object, got {type(raw).__name__}: {path}"
        )

    unknown_sections = set(raw.keys()) - ALLOWED_SECTIONS
    if unknown_sections:
        raise ValueError(
            f"Unknown field(s) {sorted(unknown_sections)} in {path}. "
            f"Allowed: {sorted(ALLOWED_SECTIONS)}"
        )

    income = raw.get("income")
    if income is not None:
        if not isinstance(income, dict):
            raise ValueError(
                f"'income' must be an object, got {type(income).__name__}: {path}"
            )
        if _is_single_income(income):
            _validate_entry(income, "'income'", ALLOWED_INCOME_FIELDS, path)
        else:
            for key, entry in income.items():
                _validate_entry(
                    entry, f"income source '{key}'", ALLOWED_INCOME_FIELDS, path
                )
                _validate_key(key, "Income source", path)

    budget = _validate_section(raw, "budget", path)
    for key, entry in budget.items():
        _validate_entry(
            entry, f"budget entry for '{key}'", ALLOWED_BUDGET_FIELDS, path
        )
        _validate_key(key, "Budget key", path)
    budgeted_categories = {split_budget_key(key)[0] for key in budget}

    reserves = _validate_section(raw, "reserves", path)
    claimed = {}
    for name, entry in reserves.items():
        label = f"reserve '{name}'"
        _validate_entry(entry, label, ALLOWED_RESERVE_FIELDS, path)

        category = entry.get("category")
        if not isinstance(category, str) or not category:
            raise ValueError(
                f"'category' in {label} must be a non-empty string in {path}."
            )
        subcategory = entry.get("subcategory")
        if "subcategory" in entry and (
            not isinstance(subcategory, str) or not subcategory
        ):
            raise ValueError(
                f"'subcategory' in {label} must be a non-empty string in {path}."
            )

        target = (category, subcategory)
        if target in claimed:
            raise ValueError(
                f"Reserves '{claimed[target]}' and '{name}' both cover "
                f"{_reserve_scope(entry)} in {path}."
            )
        claimed[target] = name

        # A whole category cannot be reserved and budgeted at once: every
        # transaction in it would count twice. A reserved subcategory is fine,
        # the budget line then sees the category without it.
        if subcategory is None and category in budgeted_categories:
            raise ValueError(
                f"Category '{category}' is covered by {label} and by a budget "
                f"line in {path}. Reserve a subcategory, or drop one of the two."
            )
        if subcategory is not None and _budget_key(category, subcategory) in budget:
            raise ValueError(
                f"'{_budget_key(category, subcategory)}' is covered by {label} "
                f"and by a budget line in {path}. Drop one of the two."
            )

    return {"income": income, "reserves": reserves, "budget": budget}


def _validate_key(key: str, label: str, path: Path) -> None:
    category, subcategory = split_budget_key(key)
    if not category or subcategory == "":
        raise ValueError(
            f"{label} '{key}' in {path} must be 'Category' or "
            f"'Category{SUBCATEGORY_SEPARATOR}Subcategory'."
        )


def _is_single_income(income: dict) -> bool:
    """One entry rather than a map of sources: its values are not all objects."""
    return not income or not all(isinstance(v, dict) for v in income.values())


def income_sources(income: Optional[dict]) -> dict:
    """The planned income as source key -> entry.

    An income given as one entry becomes a single source under ALL_INCOME,
    which covers every income row; no breakdown is shown for it.
    """
    if income is None:
        return {}
    if _is_single_income(income):
        return {ALL_INCOME: income}
    return income


def planned_income(income: Optional[dict]) -> Optional[float]:
    """The monthly target of all income sources together, or None without income."""
    if income is None:
        return None
    return sum(monthly_target(entry) for entry in income_sources(income).values())


def split_budget_key(key: str) -> tuple:
    """'Leben / Familie' -> ('Leben', 'Familie'); 'Leben' -> ('Leben', None)."""
    if SUBCATEGORY_SEPARATOR not in key:
        return key.strip(), None
    category, subcategory = key.split(SUBCATEGORY_SEPARATOR, 1)
    return category.strip(), subcategory.strip()


def _budget_key(category: str, subcategory: str) -> str:
    return f"{category}{SUBCATEGORY_SEPARATOR}{subcategory}"


def assign_budget_keys(df: pd.DataFrame, lines: dict) -> pd.Series:
    """The budget line each row counts against: its subcategory line if the
    budget has one, otherwise its category.

    A subcategory line thereby takes its rows out of the category line, the
    same precedence reserves follow. A category without any line keeps its own
    name, so its rows surface as unbudgeted.
    """
    category = df["Category"].fillna("").astype(str)
    if "Subcategory" in df.columns:
        subcategory = df["Subcategory"].fillna("").astype(str)
    else:
        subcategory = pd.Series("", index=df.index)
    specific = category + SUBCATEGORY_SEPARATOR + subcategory
    return specific.where(specific.isin(list(lines)) & (subcategory != ""), category)


def _reserve_scope(entry: dict) -> str:
    if entry.get("subcategory"):
        return f"{entry['category']} / {entry['subcategory']}"
    return entry["category"]


def monthly_target(entry: dict) -> float:
    """Target for a single month; a yearly amount is spread evenly."""
    if entry["period"] == "yearly":
        return entry["amount"] / 12
    return entry["amount"]


def net_by_category(df: pd.DataFrame, by: str = "Category") -> dict:
    """Net spending per category (or per column *by*): debits minus credits.

    Subtracting credits is what nets refunds against the category they belong
    to. A refund that carries no expense category (the catch-all rules) forms
    its own category instead, and shows up as unbudgeted.
    """
    if df.empty:
        return {}
    grouped = df.groupby(by)[["Debit in CHF", "Credit in CHF"]].sum()
    return {
        category: round(row["Debit in CHF"] - row["Credit in CHF"], 2)
        for category, row in grouped.iterrows()
    }


def assign_reserves(df: pd.DataFrame, reserves: dict) -> pd.Series:
    """Name of the reserve each row draws on, or None.

    Everything except income is eligible, transfers included: a pillar 3a
    payment typically leaves as a transfer but is exactly what a reserve is
    for. A reserve on a subcategory takes precedence over one on the whole
    category.
    """
    owner = pd.Series([None] * len(df), index=df.index, dtype=object)
    if df.empty or not reserves:
        return owner

    if "Transaction Category" in df.columns:
        tc = df["Transaction Category"].fillna("").astype(str).str.lower()
        eligible = tc != "income"
    else:
        eligible = pd.Series(True, index=df.index)
    category = df["Category"].fillna("").astype(str)
    if "Subcategory" in df.columns:
        subcategory = df["Subcategory"].fillna("").astype(str)
    else:
        subcategory = pd.Series("", index=df.index)

    # Whole-category reserves first, so that subcategory reserves overwrite them.
    for name, entry in sorted(reserves.items(), key=lambda kv: "subcategory" in kv[1]):
        mask = eligible & (category == entry["category"])
        if "subcategory" in entry:
            mask &= subcategory == entry["subcategory"]
        owner[mask] = name
    return owner


def _net_by_reserve(df: pd.DataFrame, owner: pd.Series) -> dict:
    """Debits minus credits per reserve, over the rows of *df*."""
    rows = df[owner.loc[df.index].notna()]
    if rows.empty:
        return {}
    grouped = rows.groupby(owner.loc[rows.index])[["Debit in CHF", "Credit in CHF"]].sum()
    return {
        name: round(row["Debit in CHF"] - row["Credit in CHF"], 2)
        for name, row in grouped.iterrows()
    }


def _income_actual(df: pd.DataFrame) -> float:
    """Credits minus debits over the rows categorized as income."""
    if df.empty or "Transaction Category" not in df.columns:
        return 0.0
    tc = df["Transaction Category"].fillna("").astype(str).str.lower()
    rows = df[tc == "income"]
    return round(rows["Credit in CHF"].sum() - rows["Debit in CHF"].sum(), 2)


def _income_by_source(df: pd.DataFrame, sources: dict) -> dict:
    """Credits minus debits over the income rows, per source key.

    Rows are keyed like budget lines: a subcategory source takes its rows out
    of a category source. A row no source covers keeps its own category or
    'Category / Subcategory' key, so it shows up as income without a plan.
    """
    if df.empty or "Transaction Category" not in df.columns:
        return {}
    tc = df["Transaction Category"].fillna("").astype(str).str.lower()
    rows = df[tc == "income"].copy()
    if rows.empty:
        return {}
    keys = assign_budget_keys(rows, sources)
    subcategory = rows["Subcategory"].fillna("").astype(str) if "Subcategory" in rows.columns else ""
    specific = rows["Category"].fillna("").astype(str) + SUBCATEGORY_SEPARATOR + subcategory
    # An unplanned row is named as precisely as the data allows.
    keys = keys.where(keys.isin(list(sources)) | (subcategory == ""), specific)
    rows["Income Key"] = keys
    # Adding 0.0 turns a negated zero into a plain one, which prints without a sign.
    return {
        key: -amount + 0.0
        for key, amount in net_by_category(rows, by="Income Key").items()
    }


def _rows_for_months(df: pd.DataFrame, months: Sequence[str]) -> pd.DataFrame:
    return df[df["Date"].dt.strftime("%Y-%m").isin(list(months))]


def compare_budget_to_actuals(
    df: pd.DataFrame,
    budget: dict,
    months: Sequence[str],
    month: str,
) -> BudgetComparison:
    """Compare *budget*, as returned by load_budget, against the actuals in *df*
    for *month*.

    Cumulated values run over the months in *months* up to and including
    *month*, so they follow the dataset's own period rather than the calendar.
    Rows a reserve claims count against that reserve only, never against a
    budget line or the unbudgeted list.
    """
    months = list(months)
    if month not in months:
        raise ValueError(
            f"Month '{month}' is not part of this dataset. "
            f"Available: {', '.join(months)}"
        )

    cumulated_months = months[: months.index(month) + 1]
    n_months = len(cumulated_months)
    lines_budget = budget.get("budget", {})
    reserves = budget.get("reserves", {})
    income = budget.get("income")

    month_rows = _rows_for_months(df, [month])
    cumulated_rows = _rows_for_months(df, cumulated_months)

    owner = assign_reserves(df, reserves)
    reserve_actuals = _net_by_reserve(month_rows, owner)
    ytd_reserve_actuals = _net_by_reserve(cumulated_rows, owner)

    unreserved = df[owner.isna()]
    spending = spending_rows(unreserved)
    spending["Budget Key"] = assign_budget_keys(spending, lines_budget)
    actuals = net_by_category(_rows_for_months(spending, [month]), by="Budget Key")
    ytd_actuals = net_by_category(_rows_for_months(spending, cumulated_months), by="Budget Key")

    lines = []
    for category in sorted(lines_budget):
        target = monthly_target(lines_budget[category])
        lines.append(
            BudgetLine(
                category=category,
                group=lines_budget[category]["group"],
                target=target,
                actual=actuals.get(category, 0.0),
                ytd_target=target * n_months,
                ytd_actual=ytd_actuals.get(category, 0.0),
            )
        )

    reserve_lines = []
    for name in sorted(reserves):
        entry = reserves[name]
        target = monthly_target(entry)
        reserve_lines.append(
            ReserveLine(
                name=name,
                group=entry["group"],
                category=entry["category"],
                subcategory=entry.get("subcategory"),
                target=target,
                actual=reserve_actuals.get(name, 0.0),
                ytd_target=target * n_months,
                ytd_actual=ytd_reserve_actuals.get(name, 0.0),
                yearly_amount=target * 12,
            )
        )

    availability = None
    if income is not None:
        income_target = planned_income(income)
        reserved = sum(line.target for line in reserve_lines)
        budgeted = sum(line.target for line in lines)
        availability = Availability(
            income_target=income_target,
            ytd_income_target=income_target * n_months,
            income_actual=_income_actual(month_rows),
            ytd_income_actual=_income_actual(cumulated_rows),
            reserved=reserved,
            ytd_reserved=reserved * n_months,
            budgeted=budgeted,
            ytd_budgeted=budgeted * n_months,
            sources=_income_lines(
                income_sources(income), month_rows, cumulated_rows, n_months
            ),
        )

    # Cumulated, so that a category which only occurred in an earlier month
    # does not silently drop out of the report.
    unbudgeted = sorted(
        (category, actuals.get(category, 0.0), ytd_amount)
        for category, ytd_amount in ytd_actuals.items()
        if category not in lines_budget
    )
    without_actuals = sorted(
        category for category in lines_budget if category not in ytd_actuals
    )

    return BudgetComparison(
        month=month,
        lines=lines,
        unbudgeted=unbudgeted,
        without_actuals=without_actuals,
        reserves=reserve_lines,
        availability=availability,
        groups=group_totals(lines, reserve_lines, unbudgeted),
        cumulated_months=cumulated_months,
    )


def _income_lines(sources: dict, month_rows, cumulated_rows, n_months: int) -> list:
    """One line per planned source, then one per income key without a plan.
    Empty for an income given as one entry, which has nothing to break down."""
    if ALL_INCOME in sources:
        return []
    actuals = _income_by_source(month_rows, sources)
    ytd_actuals = _income_by_source(cumulated_rows, sources)
    lines = []
    for key in sorted(sources):
        target = monthly_target(sources[key])
        lines.append(IncomeLine(
            source=key,
            target=target,
            actual=actuals.get(key, 0.0),
            ytd_target=target * n_months,
            ytd_actual=ytd_actuals.get(key, 0.0),
        ))
    # Cumulated, like the unbudgeted categories, so an earlier month stays visible.
    for key in sorted(k for k in ytd_actuals if k not in sources):
        lines.append(IncomeLine(
            source=key,
            target=0.0,
            actual=actuals.get(key, 0.0),
            ytd_target=0.0,
            ytd_actual=ytd_actuals[key],
            planned=False,
        ))
    return lines


def group_totals(lines: list, reserves: list, unbudgeted: list) -> list:
    """Reserves and budget lines added up per group, in GROUPS order, for the
    groups that occur. Spending without a budget line follows as its own entry:
    it is consumption all the same, and leaving it out would flatter the figure.
    """
    totals = []
    for group in GROUPS:
        members = [m for m in (*lines, *reserves) if m.group == group]
        if members:
            totals.append(GroupTotal(
                group=group,
                target=sum(m.target for m in members),
                actual=sum(m.actual for m in members),
                ytd_target=sum(m.ytd_target for m in members),
                ytd_actual=sum(m.ytd_actual for m in members),
            ))
    if unbudgeted:
        totals.append(GroupTotal(
            group=None,
            target=0.0,
            actual=sum(actual for _, actual, _ in unbudgeted),
            ytd_target=0.0,
            ytd_actual=sum(ytd for _, _, ytd in unbudgeted),
        ))
    return totals


def consumption(groups: list) -> GroupTotal:
    """Everything except the savings group: what the income is spent on."""
    rest = [g for g in groups if g.group != SAVINGS_GROUP]
    return GroupTotal(
        group=None,
        target=sum(g.target for g in rest),
        actual=sum(g.actual for g in rest),
        ytd_target=sum(g.ytd_target for g in rest),
        ytd_actual=sum(g.ytd_actual for g in rest),
    )


def savings(groups: list) -> GroupTotal:
    """The savings group alone; all zero if the budget has none."""
    own = [g for g in groups if g.group == SAVINGS_GROUP]
    return GroupTotal(
        group=SAVINGS_GROUP,
        target=sum(g.target for g in own),
        actual=sum(g.actual for g in own),
        ytd_target=sum(g.ytd_target for g in own),
        ytd_actual=sum(g.ytd_actual for g in own),
    )


def _fmt(value: Optional[float]) -> str:
    """Format an amount in Swiss notation, e.g. -1'369.40."""
    if value is None:
        return "—"
    return f"{value:,.2f}".replace(",", "'")


def _fmt_pct(value: Optional[float]) -> str:
    if value is None:
        return "—"
    return f"{value:+.0f}%"


def _fmt_share(value: Optional[float]) -> str:
    if value is None:
        return "—"
    return f"{value:.0f}%"


def _ratio(part: float, whole: float) -> Optional[float]:
    """*part* as a percentage of *whole*; None if there is no income to relate to."""
    if not whole:
        return None
    return part / whole * 100


def _format_groups(comparison: BudgetComparison) -> list:
    """The group subtotals, and with an income the consumption measures."""
    out = ["", f"{'Gruppe':<24}{'Soll':>12}{'Ist':>12}{'Kum. Soll':>14}{'Kum. Ist':>12}",
           "-" * 74]
    for g in comparison.groups:
        label = g.label if g.group else f"{g.label} *"
        out.append(
            f"{label:<24}{_fmt(g.target):>12}{_fmt(g.actual):>12}"
            f"{_fmt(g.ytd_target):>14}{_fmt(g.ytd_actual):>12}"
        )

    if any(g.group is None for g in comparison.groups):
        out.append("* zählt automatisch zum Konsum")

    summary = comparison.consumption_summary
    if summary is None:
        return out

    out.append("-" * 74)
    widths = (12, 12, 14, 12)
    for label, measure, fmt in (
        ("Konsum (ohne Sparen)", summary.consumption, _fmt),
        ("Einkommen − Konsum", summary.income_minus_consumption, _fmt),
        ("Konsum in % Einkommen", summary.share_of_income, _fmt_share),
        ("Sparquote", summary.savings_rate, _fmt_share),
    ):
        out.append(f"{label:<24}" + "".join(f"{fmt(v):>{w}}" for v, w in zip(_columns(measure), widths)))
    return out


def _format_income_sources(sources: list) -> list:
    out = ["", f"{'Einkommen':<28}{'Soll':>12}{'Ist':>12}{'Kum. Soll':>14}{'Kum. Ist':>12}",
           "-" * 78]
    for line in sources:
        label = line.source if line.planned else f"{line.source} *"
        out.append(
            f"{label:<28}{_fmt(line.target):>12}{_fmt(line.actual):>12}"
            f"{_fmt(line.ytd_target):>14}{_fmt(line.ytd_actual):>12}"
        )
    if not all(line.planned for line in sources):
        out.append("* ohne Einkommensplan")
    return out


def format_report(comparison: BudgetComparison, source_label: str) -> str:
    """Render the comparison as a plain-text table."""
    out = []
    out.append(f"Budget vs. Ist — {source_label}, {_month_label(comparison.month)}")

    a = comparison.availability
    if a is not None:
        out.append("")
        out.append(f"{'Verfügbarkeit':<20}{'Monat':>12}{'Kum.':>14}")
        out.append("-" * 46)
        for label, value, ytd_value in (
            ("Einkommen Soll", a.income_target, a.ytd_income_target),
            ("Einkommen Ist", a.income_actual, a.ytd_income_actual),
            ("− Reservationen", a.reserved, a.ytd_reserved),
            ("= Frei verteilbar", a.free, a.ytd_free),
            ("− Budgetiert", a.budgeted, a.ytd_budgeted),
            ("= Nicht verplant", a.unplanned, a.ytd_unplanned),
        ):
            out.append(f"{label:<20}{_fmt(value):>12}{_fmt(ytd_value):>14}")

    if a is not None and a.sources:
        out.extend(_format_income_sources(a.sources))

    if comparison.groups:
        out.extend(_format_groups(comparison))

    if comparison.reserves:
        out.append("")
        out.append(
            f"{'Reservation':<20}{'Kategorie':<28}{'Soll':>12}{'Ist':>12}"
            f"{'Kum. Soll':>14}{'Kum. Ist':>12}{'Topf':>12}{'Jahr':>12}"
        )
        out.append("-" * 122)
        for r in comparison.reserves:
            out.append(
                f"{r.name:<20}{r.scope:<28}{_fmt(r.target):>12}{_fmt(r.actual):>12}"
                f"{_fmt(r.ytd_target):>14}{_fmt(r.ytd_actual):>12}"
                f"{_fmt(r.balance):>12}{_fmt(r.yearly_amount):>12}"
            )
        out.append("-" * 122)
        t = comparison.reserve_totals
        out.append(
            f"{'Summe':<48}"
            f"{_fmt(t.target):>12}{_fmt(t.actual):>12}"
            f"{_fmt(t.ytd_target):>14}{_fmt(t.ytd_actual):>12}"
            f"{_fmt(t.balance):>12}{_fmt(t.yearly_amount):>12}"
        )

    out.append("")
    out.append(
        f"{'Kategorie':<28}{'Soll':>12}{'Ist':>12}{'Abw.':>12}{'Abw.%':>8}"
        f"{'Kum. Soll':>14}{'Kum. Ist':>12}{'Kum. Abw.':>12}"
    )
    out.append("-" * 110)

    for line in comparison.lines:
        out.append(
            f"{line.category:<28}"
            f"{_fmt(line.target):>12}{_fmt(line.actual):>12}"
            f"{_fmt(line.variance):>12}{_fmt_pct(line.variance_pct):>8}"
            f"{_fmt(line.ytd_target):>14}{_fmt(line.ytd_actual):>12}"
            f"{_fmt(line.ytd_variance):>12}"
        )

    if comparison.lines:
        out.append("-" * 110)
        t = comparison.line_totals
        out.append(
            f"{'Summe':<28}"
            f"{_fmt(t.target):>12}{_fmt(t.actual):>12}{_fmt(t.variance):>12}"
            f"{'':>8}"
            f"{_fmt(t.ytd_target):>14}{_fmt(t.ytd_actual):>12}{_fmt(t.ytd_variance):>12}"
        )

    if comparison.unbudgeted:
        out.append("")
        out.append("Ohne Budgetzeile (Ist vorhanden):")
        for category, amount, ytd_amount in comparison.unbudgeted:
            # Widths line the two amounts up under 'Ist' and 'Kum. Ist'.
            out.append(f"   {category:<25}{_fmt(amount):>24}{_fmt(ytd_amount):>46}")

    if comparison.without_actuals:
        out.append("")
        out.append("Ohne Ist-Werte (Budget vorhanden):")
        for category in comparison.without_actuals:
            out.append(f"   {category}")

    return "\n".join(out)


# Version of the JSON layout below. Raise it when a field is renamed, removed or changes
# meaning; adding a field does not need a new version.
JSON_SCHEMA_VERSION = 1


def _json_amount(value: float) -> float:
    # Adding 0.0 turns a rounded -0.0 into 0.0, which json would print as "-0.0".
    return round(value, 2) + 0.0


def _json_pct(value: Optional[float]) -> Optional[float]:
    return None if value is None else round(value, 1) + 0.0


def _json_columns(item, variance: bool = False, variance_pct: bool = False) -> dict:
    """The four report columns of *item* as {"month": {...}, "cumulated": {...}}."""
    month = {"target": _json_amount(item.target), "actual": _json_amount(item.actual)}
    cumulated = {"target": _json_amount(item.ytd_target), "actual": _json_amount(item.ytd_actual)}
    if variance:
        month["variance"] = _json_amount(item.variance)
        cumulated["variance"] = _json_amount(item.ytd_variance)
    if variance_pct:
        month["variance_pct"] = _json_pct(item.variance_pct)
        cumulated["variance_pct"] = _json_pct(item.ytd_variance_pct)
    return {"month": month, "cumulated": cumulated}


def _json_consumption(summary: Optional[ConsumptionSummary]) -> Optional[dict]:
    if summary is None:
        return None
    measures = (
        ("consumption", _columns(summary.consumption), _json_amount),
        ("savings", _columns(summary.savings), _json_amount),
        ("income_minus_consumption", _columns(summary.income_minus_consumption), _json_amount),
        ("share_of_income_pct", _columns(summary.share_of_income), _json_pct),
        ("savings_rate_pct", _columns(summary.savings_rate), _json_pct),
    )
    def cell(i: int) -> dict:
        # Column order of _columns: month target, month actual, cumulated target, cumulated actual.
        return {name: fmt(values[i]) for name, values, fmt in measures}

    return {
        "month": {"target": cell(0), "actual": cell(1)},
        "cumulated": {"target": cell(2), "actual": cell(3)},
    }


def _json_availability(a: Optional[Availability]) -> Optional[dict]:
    if a is None:
        return None
    return {
        "month": {
            "income_target": _json_amount(a.income_target),
            "income_actual": _json_amount(a.income_actual),
            "reserved": _json_amount(a.reserved),
            "free": _json_amount(a.free),
            "budgeted": _json_amount(a.budgeted),
            "unplanned": _json_amount(a.unplanned),
        },
        "cumulated": {
            "income_target": _json_amount(a.ytd_income_target),
            "income_actual": _json_amount(a.ytd_income_actual),
            "reserved": _json_amount(a.ytd_reserved),
            "free": _json_amount(a.ytd_free),
            "budgeted": _json_amount(a.ytd_budgeted),
            "unplanned": _json_amount(a.ytd_unplanned),
        },
    }


def _json_key(key: str) -> dict:
    category, subcategory = split_budget_key(key)
    return {"key": key, "category": category, "subcategory": subcategory}


def comparison_to_dict(
    comparison: BudgetComparison, run_dir: Path, budget_path: Path, file_count: int
) -> dict:
    """The comparison as the documented JSON layout (README, "Budget report as JSON").

    Built field by field rather than with dataclasses.asdict, so that renaming an
    internal field cannot change the layout others read. Every value comes from the
    comparison; nothing is computed here beyond rounding.
    """
    a = comparison.availability
    reserve_totals = comparison.reserve_totals
    return {
        "schema_version": JSON_SCHEMA_VERSION,
        "run_dir": run_dir.as_posix(),
        "budget_file": budget_path.name,
        "categorized_files": file_count,
        "month": comparison.month,
        "cumulated_months": list(comparison.cumulated_months),
        "availability": _json_availability(a),
        "income_sources": [
            {"source": s.source, "planned": s.planned, **_json_columns(s)}
            for s in (a.sources if a else [])
        ],
        "groups": [
            {"group": g.group, "label": g.label, **_json_columns(g)} for g in comparison.groups
        ],
        "consumption": _json_consumption(comparison.consumption_summary),
        "reserves": [
            {
                "name": r.name,
                "group": r.group,
                "category": r.category,
                "subcategory": r.subcategory,
                **_json_columns(r),
                "pot": _json_amount(r.balance),
                "yearly": _json_amount(r.yearly_amount),
            }
            for r in comparison.reserves
        ],
        "reserve_totals": {
            **_json_columns(reserve_totals),
            "pot": _json_amount(reserve_totals.balance),
            "yearly": _json_amount(reserve_totals.yearly_amount),
        },
        "lines": [
            {**_json_key(l.category), "group": l.group, **_json_columns(l, variance=True, variance_pct=True)}
            for l in comparison.lines
        ],
        "line_totals": _json_columns(comparison.line_totals, variance=True),
        "unbudgeted": [
            {
                **_json_key(key),
                "month": {"actual": _json_amount(actual)},
                "cumulated": {"actual": _json_amount(ytd_actual)},
            }
            for key, actual, ytd_actual in comparison.unbudgeted
        ],
        "without_actuals": list(comparison.without_actuals),
    }


def resolve_budget_path(run_dir: Path, budget_arg: Optional[str]) -> Path:
    """The budget file to compare against.

    Without *budget_arg* it is the dataset's own budget.json. Otherwise the
    path is taken as given if it exists, else looked up inside the dataset
    directory, so that a draft next to budget.json can be named by file name
    alone.
    """
    if not budget_arg:
        return run_dir / "budget.json"
    given = Path(budget_arg)
    if given.exists() or given.is_absolute():
        return given
    return run_dir / given


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compare a dataset's budget.json against its actual spending."
    )
    parser.add_argument(
        "run_dir",
        help="Dataset directory or shorthand under data/ (for example: example)",
    )
    parser.add_argument(
        "--month",
        help="Month to report, as YYYY-MM (default: the dataset's last month)",
    )
    parser.add_argument(
        "--budget",
        metavar="FILE",
        help=(
            "Alternative budget file instead of <run_dir>/budget.json, for example a "
            "draft for next year. A relative path is looked up from the current "
            "directory first, then inside the dataset directory."
        ),
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help=(
            "Print the figures as JSON instead of tables (layout: README, "
            "'Budget report as JSON'). Errors then go to stderr, so stdout is "
            "either valid JSON or empty."
        ),
    )
    args = parser.parse_args(argv)

    def fail(message: str) -> int:
        print(f"❌ {message}", file=sys.stderr if args.json else sys.stdout)
        return 1

    try:
        run_dir = _resolve_run_directory(args.run_dir)
    except FileNotFoundError as e:
        return fail(str(e))

    budget_path = resolve_budget_path(run_dir, args.budget)
    if not budget_path.is_file():
        return fail(f"Budget file not found: {budget_path}")

    try:
        budget = load_budget(budget_path)
    except (ValueError, json.JSONDecodeError) as e:
        return fail(str(e))

    try:
        df, file_count = load_dataset_categorized_csvs(run_dir)
        months = load_months_metadata(run_dir)
    except Exception as e:
        return fail(str(e))

    if not months:
        return fail(f"No months recorded in {run_dir / 'metadata' / 'months.json'}")

    month = args.month or months[-1]
    try:
        comparison = compare_budget_to_actuals(df, budget, months, month)
    except ValueError as e:
        return fail(str(e))

    if args.json:
        report = comparison_to_dict(comparison, run_dir, budget_path, file_count)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    source_label = (
        f"{run_dir} ({file_count} categorized file(s)), Budget: {budget_path.name}"
    )
    print(format_report(comparison, source_label))
    return 0


if __name__ == "__main__":
    sys.exit(main())
