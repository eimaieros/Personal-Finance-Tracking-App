"""A terminal expense tracker."""

from __future__ import annotations

import calendar
import csv
import datetime
import sys
from decimal import Decimal
from pathlib import Path

from expense import CATEGORIES, Expense, InvalidExpense, parse_amount, parse_date

# Next to this file, wherever it is run from.
LEDGER = Path(__file__).with_name("expenses.csv")


USAGE = """Expense tracker.

  python expense_tracker.py               record expenses, then summarise this month
  python expense_tracker.py --summary     summarise this month and exit
  python expense_tracker.py --month 2026-07   a specific month
  python expense_tracker.py --all         the whole ledger

Without --month or --all, the summary is of this month.
"""


def parse_args(argv: list[str]) -> tuple[tuple[int, int] | None, bool] | None:
    """(month, summary only), or None if it was asked for help."""
    today = datetime.date.today()
    month: tuple[int, int] | None = (today.year, today.month)
    summary_only = False

    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in {"-h", "--help"}:
            return None
        elif arg == "--all":
            month = None
        elif arg in {"-s", "--summary"}:
            summary_only = True
        elif arg == "--month":
            if i + 1 >= len(argv):
                raise InvalidExpense("--month needs a value, like --month 2026-07.")
            month = parse_month(argv[i + 1])
            i += 1
        else:
            raise InvalidExpense(f"Unknown option {arg!r}. Try --help.")
        i += 1

    return month, summary_only


def parse_month(raw: str) -> tuple[int, int]:
    """"2026-07" as (2026, 7)."""
    try:
        year_s, month_s = raw.strip().split("-")
        year, month = int(year_s), int(month_s)
    except ValueError:
        raise InvalidExpense(f"Could not read {raw!r} as a month. Use YYYY-MM.") from None
    if not 1 <= month <= 12:
        raise InvalidExpense(f"{month} is not a month.")
    if not 1970 <= year <= 9999:
        raise InvalidExpense(f"{year} is not a year this program will believe.")
    return year, month


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv

    try:
        parsed = parse_args(argv)
    except InvalidExpense as e:
        print(e, file=sys.stderr)
        return 2
    if parsed is None:
        print(USAGE)
        return 0
    month, summary_only = parsed

    if summary_only:
        summarise(LEDGER, month)
        return 0

    print("Expense tracker. Blank name to stop.\n")

    added = 0
    while True:
        try:
            expense = ask_for_expense()
        except (EOFError, KeyboardInterrupt):  # Ctrl+D and Ctrl+C stop it too
            print("\n")
            break
        if expense is None:
            break
        append(expense, LEDGER)
        added += 1
        print(f"  saved: {expense.name} — {expense.amount:.2f} EUR\n")

    if added:
        print(f"{added} expense{'s' if added != 1 else ''} added.\n")

    summarise(LEDGER, month)
    return 0


def ask_for_expense() -> Expense | None:
    """One expense, or None when the name is left blank. Asks again after a typo."""
    name = input("Expense name: ").strip()
    if not name:
        return None

    while True:
        try:
            amount = parse_amount(input("Amount (EUR): "))
            break
        except InvalidExpense as e:
            print(f"  {e}")

    while True:
        print("\nCategory:")
        for i, category in enumerate(CATEGORIES, start=1):
            print(f"  {i}. {category}")
        choice = input(f"Pick one [1-{len(CATEGORIES)}]: ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(CATEGORIES):
            category = CATEGORIES[int(choice) - 1]
            break
        print("  Not one of the options.")

    return Expense(name=name, category=category, amount=amount)


def append(expense: Expense, path: Path) -> None:
    """Add a row. Through csv, because a name may have a comma in it."""
    before = path.read_bytes() if path.exists() else b""
    with path.open("a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        if not before:
            writer.writerow(["name", "amount", "category", "date"])
        elif not before.endswith(b"\n"):
            # Not every editor ends the last line, and this row would become part of it.
            f.write("\r\n")
        writer.writerow([
            expense.name,
            f"{expense.amount:.2f}",
            expense.category,
            (expense.date or datetime.date.today()).isoformat(),
        ])


def read(path: Path) -> list[Expense]:
    """The ledger. A row that can't be read is skipped, and said so."""
    if not path.exists():
        return []

    out: list[Expense] = []
    # utf-8-sig: Excel puts a mark at the start of the files it saves.
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        for line, row in enumerate(csv.reader(f)):
            if not row or (line == 0 and row[:2] == ["name", "amount"]):
                continue
            try:
                out.append(Expense(
                    name=row[0],
                    category=normalise_category(row[2]),
                    amount=parse_amount(row[1]),
                    date=parse_date(row[3]) if len(row) > 3 else None,
                ))
            except (IndexError, ValueError, InvalidExpense):
                print(f"  skipped an unreadable row: {','.join(row)}", file=sys.stderr)
    return out


def normalise_category(raw: str) -> str:
    """The category a row was stored with, as one of today's.

    The first version stored "🕶  Clothing", emoji and all."""
    letters = "".join(c for c in raw if c.isalpha() or c.isspace()).strip()
    for known in CATEGORIES:
        if letters.casefold() == known.casefold():
            return known
    return raw  # Expense refuses it


def in_month(expenses: list[Expense], year: int, month: int) -> list[Expense]:
    """The rows of one month."""
    return [
        e for e in expenses
        if e.date is not None and e.date.year == year and e.date.month == month
    ]


def summarise(path: Path, month: tuple[int, int] | None = None) -> None:
    """Print where the money went, in one month or in all of them (None)."""
    everything = read(path)
    if not everything:
        print("Nothing recorded yet.")
        return

    if month is None:
        expenses, label = everything, "all time"
        undated = 0
    else:
        year, mon = month
        expenses = in_month(everything, year, mon)
        label = f"{calendar.month_name[mon]} {year}"
        undated = sum(1 for e in everything if e.date is None)

    if not expenses:
        print(f"Nothing recorded in {label}.")
        if undated:
            print(f"  ({undated} row(s) have no date — try --all.)")
        return

    by_category: dict[str, Decimal] = {}
    for e in expenses:
        by_category[e.category] = by_category.get(e.category, Decimal("0")) + e.amount

    total = sum((e.amount for e in expenses), start=Decimal("0"))
    largest = max(len(c) for c in by_category)
    largest = max(largest, len("Per day so far"))

    print(f"{label} — {len(expenses)} expense{'s' if len(expenses) != 1 else ''}")
    print("By category")
    for category, amount in sorted(by_category.items(), key=lambda kv: -kv[1]):
        share = amount / total * 100
        print(f"  {category:<{largest}}  {amount:>9.2f} EUR  {share:>5.1f}%")

    print(f"\n  {'Total':<{largest}}  {total:>9.2f} EUR")

    # A daily average only means something in the month that is under way.
    today = datetime.date.today()
    if month == (today.year, today.month):
        days_in_month = calendar.monthrange(today.year, today.month)[1]
        remaining = days_in_month - today.day
        print(f"  {'Per day so far':<{largest}}  {total / today.day:>9.2f} EUR")
        if remaining > 0:
            print(f"  {remaining} day{'s' if remaining != 1 else ''} left in the month.")

    if undated:
        print(f"\n  {undated} row(s) with no date are not counted here. --all includes them.")


if __name__ == "__main__":
    raise SystemExit(main())
