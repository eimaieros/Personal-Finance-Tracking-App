# Expense tracker

[![CI](https://github.com/eimaieros/Personal-Finance-Tracking-App/actions/workflows/ci.yml/badge.svg)](https://github.com/eimaieros/Personal-Finance-Tracking-App/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

You type what you spent, it adds a row to a CSV file and shows you where the money
went. In a terminal, in Python 3.11 or later, with nothing to install.

```text
$ python expense_tracker.py
Expense name: Almoço, Lisboa
Amount (EUR): 12,50
…
December 2026 — 14 expenses
By category
  Supermarket        184.20 EUR   52.4%
  Restaurants         96.50 EUR   27.5%
  Transport           70.80 EUR   20.1%

  Total              351.50 EUR
  Per day so far      15.28 EUR
  8 days left in the month.
```

```bash
python expense_tracker.py                    # write some down, then this month
python expense_tracker.py --summary          # only the summary
python expense_tracker.py --month 2026-07    # of another month
python expense_tracker.py --all              # of everything
```

## Things it is careful with

- **Amounts as people type them.** `25,50`, `25.50`, `1.234,56` and `25,50 €` all
  work, typed or copied from a bank's website. `1.234` doesn't: here it is a
  thousand and something, elsewhere it is 1 and a bit, so it asks again instead of
  guessing.
- **Cents.** Amounts are `Decimal`, rounded once, so `0.10 + 0.20` is `0.30`.
- **The file.** A name may have commas, quotes and line breaks in it. A row that
  can't be read is skipped, and it says which. A file that Excel has saved still
  opens, if it kept the commas between the columns.
- **Old files.** The first version, from February 2025, had no dates and put an
  emoji in front of the category. Those rows are still read, and count for `--all`.
  There is one in `expenses.csv`.

## What it doesn't do

Edit or delete a row, budgets, other currencies, search. The categories are a list
in [`expense.py`](expense.py).

## Tests

```bash
pip install pytest && pytest
```

MIT © [Rodrigo Figueiredo](https://rodrigofigueiredo.dev)
