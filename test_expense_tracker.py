"""pip install pytest && pytest"""

import csv
import dataclasses
import datetime
from decimal import Decimal

import pytest

import expense_tracker
from expense import CATEGORIES, Expense, InvalidExpense, parse_amount
from expense_tracker import (
    append, in_month, main, parse_args, parse_month, read, summarise,
)


# --- Writing and reading back ---

def test_a_comma_in_the_name_survives_a_round_trip(tmp_path):
    ledger = tmp_path / "expenses.csv"
    append(Expense(name="Almoço, Lisboa", category="Restaurants", amount=12.5), ledger)

    (back,) = read(ledger)
    assert back.name == "Almoço, Lisboa"
    assert back.amount == 12.5
    assert back.category == "Restaurants"


@pytest.mark.parametrize("name", [
    'Café "do canto"',
    "Livro; e caderno",
    "Multi\nlinha",
])
def test_awkward_names_survive_a_round_trip(tmp_path, name):
    ledger = tmp_path / "expenses.csv"
    append(Expense(name=name, category="Various", amount=1.0), ledger)
    (back,) = read(ledger)
    assert back.name == name


def test_a_ledger_whose_last_line_has_no_end_keeps_both_rows(tmp_path):
    """Saved by hand in an editor that doesn't add one."""
    ledger = tmp_path / "expenses.csv"
    ledger.write_text("name,amount,category,date\nPão,0.90,Supermarket,2026-07-14", encoding="utf-8")
    append(Expense(name="Café", category="Restaurants", amount=1.2), ledger)
    assert [(e.name, e.date is None) for e in read(ledger)] == [("Pão", False), ("Café", False)]


# --- Amounts ---

@pytest.mark.parametrize("raw,expected", [
    ("25.50", Decimal("25.50")),
    ("25,50", Decimal("25.50")),
    (" 25,50 ", Decimal("25.50")),
    ("25,50 €", Decimal("25.50")),
    ("1.234,56", Decimal("1234.56")),
    ("1,234.56", Decimal("1234.56")),
    ("7", Decimal("7.00")),
    ("25,50 EUR", Decimal("25.50")),
    ("0,125", Decimal("0.13")),
    # Copied from a bank's website, with spaces that don't break.
    ("1\u00a0234,56\u00a0€", Decimal("1234.56")),
    ("1\u202f234,56\u202f€", Decimal("1234.56")),
])
def test_amounts_are_read_the_way_people_write_them(raw, expected):
    assert parse_amount(raw) == expected


def test_binary_float_noise_never_reaches_the_ledger():
    amount = Expense(name="x", category="Various", amount=0.1 + 0.2).amount
    assert amount == Decimal("0.30")


def test_half_a_cent_rounds_up_for_money():
    assert Expense(name="x", category="Various", amount=Decimal("1.005")).amount == Decimal("1.01")


@pytest.mark.parametrize("raw", ["1.234", "1,234", "12.500 €"])
def test_an_amount_that_can_be_read_two_ways_is_asked_again(raw):
    """1.234 is a thousand and something here, and 1.23 elsewhere."""
    with pytest.raises(InvalidExpense, match="two ways"):
        parse_amount(raw)


@pytest.mark.parametrize("raw", [
    "", "abc", "-5", "0", "1,2,3",
    "nan", "inf", "-inf", "1e309",
])
def test_bad_amounts_raise_something_a_human_can_read(raw):
    with pytest.raises(InvalidExpense):
        parse_amount(raw)


# --- What an expense can be ---

def test_an_expense_needs_a_name():
    with pytest.raises(InvalidExpense):
        Expense(name="   ", category="Various", amount=1.0)


def test_an_expense_needs_a_known_category():
    with pytest.raises(InvalidExpense):
        Expense(name="x", category="Bitcoin", amount=1.0)


def test_an_expense_needs_a_positive_amount():
    with pytest.raises(InvalidExpense):
        Expense(name="x", category="Various", amount=0)


@pytest.mark.parametrize("amount", [float("nan"), float("inf")])
def test_an_expense_refuses_non_finite_amounts(amount):
    with pytest.raises(InvalidExpense):
        Expense(name="x", category="Various", amount=amount)


def test_an_expense_cannot_be_changed_after_it_exists():
    e = Expense(name="x", category="Various", amount=1.0)
    with pytest.raises(dataclasses.FrozenInstanceError):
        e.amount = 99  # type: ignore[misc]


def test_the_repr_uses_one_currency():
    r = repr(Expense(name="x", category="Various", amount=1.0))
    assert "EUR" in r and "$" not in r


# --- The conversation ---

@pytest.mark.parametrize("key", [EOFError, KeyboardInterrupt])
def test_stopping_halfway_keeps_what_was_saved(tmp_path, monkeypatch, capsys, key):
    answers = iter(["Café", "1,20", "4", "Pão"])

    def typed(prompt=""):
        try:
            return next(answers)
        except StopIteration:
            raise key from None

    monkeypatch.setattr("builtins.input", typed)
    monkeypatch.setattr(expense_tracker, "LEDGER", tmp_path / "expenses.csv")
    assert main([]) == 0
    assert [e.name for e in read(tmp_path / "expenses.csv")] == ["Café"]
    assert "1 expense added." in capsys.readouterr().out


# --- Ledgers from the first version, or edited by hand ---

def test_a_corrupt_row_is_skipped_not_fatal(tmp_path, capsys):
    ledger = tmp_path / "expenses.csv"
    ledger.write_text(
        "name,amount,category,date\n"
        "Boa,10.00,Various,2026-01-01\n"
        "isto,nao,e,uma,line,valida\n"
        "Outra,5.00,Leisure,2026-01-02\n",
        encoding="utf-8",
    )
    rows = read(ledger)
    assert [e.name for e in rows] == ["Boa", "Outra"]
    assert "skipped" in capsys.readouterr().err


def test_a_ledger_from_the_old_version_still_reads(tmp_path):
    """No header, three columns, no date."""
    ledger = tmp_path / "expenses.csv"
    ledger.write_text("Calças,25.0,Clothing\n", encoding="utf-8")
    (back,) = read(ledger)
    assert back.name == "Calças" and back.amount == 25.0


def test_a_ledger_saved_by_excel_still_reads(tmp_path, capsys):
    ledger = tmp_path / "expenses.csv"
    ledger.write_text("name,amount,category,date\nCafé,1.20,Various,2026-01-01\n", encoding="utf-8-sig")
    assert [e.name for e in read(ledger)] == ["Café"]
    assert capsys.readouterr().err == ""


def test_something_called_name_is_an_expense_too(tmp_path):
    ledger = tmp_path / "expenses.csv"
    append(Expense(name="name", category="Various", amount=1.0), ledger)
    assert [e.name for e in read(ledger)] == ["name"]


def test_a_missing_ledger_is_empty_not_an_error(tmp_path):
    assert read(tmp_path / "nao-existe.csv") == []


def test_summarising_nothing_says_so(tmp_path, capsys):
    summarise(tmp_path / "vazio.csv")
    assert "Nothing recorded" in capsys.readouterr().out


def test_the_header_is_written_exactly_once(tmp_path):
    ledger = tmp_path / "expenses.csv"
    for i in range(3):
        append(Expense(name=f"n{i}", category="Various", amount=1.0), ledger)

    with ledger.open(encoding="utf-8", newline="") as f:
        lines = list(csv.reader(f))
    assert lines[0][0] == "name"
    assert sum(1 for line in lines if line and line[0] == "name") == 1
    assert len(lines) == 4


def test_append_preserves_an_explicit_date(tmp_path):
    ledger = tmp_path / "expenses.csv"
    append(
        Expense(
            name="historic",
            category="Various",
            amount=1.0,
            date=datetime.date(2024, 2, 29),
        ),
        ledger,
    )
    assert read(ledger)[0].date == datetime.date(2024, 2, 29)


def test_totals_add_up(tmp_path, capsys):
    ledger = tmp_path / "expenses.csv"
    append(Expense(name="a", category="Various", amount=10.0), ledger)
    append(Expense(name="b", category="Leisure", amount=5.50), ledger)
    summarise(ledger)
    out = capsys.readouterr().out
    assert "15.50" in out


def test_every_category_is_accepted():
    for c in CATEGORIES:
        assert Expense(name="x", category=c, amount=1.0).category == c


def test_the_old_emoji_categories_still_read(tmp_path):
    ledger = tmp_path / "expenses.csv"
    ledger.write_text(
        "Calças,25.0,🕶  Clothing\n"
        "Bilhete,3.20,🚗 Transport\n"
        "Jantar,18.00,🍽  Restaurants\n",
        encoding="utf-8",
    )
    rows = read(ledger)
    assert [e.category for e in rows] == ["Clothing", "Transport", "Restaurants"]
    assert sum(e.amount for e in rows) == Decimal("46.20")


def test_an_unknown_category_is_still_skipped(tmp_path, capsys):
    ledger = tmp_path / "expenses.csv"
    ledger.write_text("x,1.0,Crypto\n", encoding="utf-8")
    assert read(ledger) == []
    assert "skipped" in capsys.readouterr().err


# --- One month, or all of them ---

def _ledger(tmp_path, lines):
    p = tmp_path / "expenses.csv"
    p.write_text("name,amount,category,date\n" + "".join(lines), encoding="utf-8")
    return p


def test_the_date_column_is_read_back(tmp_path):
    ledger = _ledger(tmp_path, ["Almoço,12.50,Restaurants,2026-07-14\n"])
    (back,) = read(ledger)
    assert back.date == datetime.date(2026, 7, 14)


def test_a_row_with_no_date_is_still_an_expense(tmp_path):
    ledger = tmp_path / "expenses.csv"
    ledger.write_text("Calças,25.0,Clothing\n", encoding="utf-8")
    (back,) = read(ledger)
    assert back.amount == 25.0
    assert back.date is None


def test_an_unreadable_date_does_not_lose_the_row(tmp_path):
    ledger = _ledger(tmp_path, ["x,1.00,Various,not-a-date\n"])
    (back,) = read(ledger)
    assert back.amount == 1.0 and back.date is None


def test_a_month_is_a_month(tmp_path):
    ledger = _ledger(tmp_path, [
        "junho,10.00,Various,2026-06-30\n",
        "julho a,20.00,Various,2026-07-01\n",
        "julho b,5.00,Leisure,2026-07-31\n",
        "agosto,99.00,Various,2026-08-01\n",
    ])
    julho = in_month(read(ledger), 2026, 7)
    assert sorted(e.amount for e in julho) == [5.0, 20.0]


def test_the_summary_defaults_to_one_month(tmp_path, capsys):
    ledger = _ledger(tmp_path, [
        "março,300.00,Various,2026-03-05\n",
        "abril,300.00,Various,2026-04-05\n",
        "julho,40.00,Various,2026-07-05\n",
    ])
    summarise(ledger, (2026, 7))
    out = capsys.readouterr().out
    assert "40.00" in out
    assert "300.00" not in out, "another month leaked into this one"
    assert "July 2026" in out


def test_all_time_prints_no_daily_average(tmp_path, capsys):
    ledger = _ledger(tmp_path, [
        "março,300.00,Various,2026-03-05\n",
        "julho,40.00,Various,2026-07-05\n",
    ])
    summarise(ledger, None)
    out = capsys.readouterr().out
    assert "340.00" in out
    assert "Per day" not in out


def test_an_empty_month_says_so_and_points_at_all(tmp_path, capsys):
    ledger = tmp_path / "expenses.csv"
    ledger.write_text("antigo,25.0,Clothing\n", encoding="utf-8")
    summarise(ledger, (2026, 8))
    out = capsys.readouterr().out
    assert "Nothing recorded in August 2026" in out
    assert "--all" in out, "a dead end is not an answer"


def test_undated_rows_are_flagged_not_silently_dropped(tmp_path, capsys):
    ledger = tmp_path / "expenses.csv"
    ledger.write_text(
        "name,amount,category,date\n"
        "sem data,10.00,Various,\n"
        "com data,5.00,Various,2026-08-02\n",
        encoding="utf-8",
    )
    summarise(ledger, (2026, 8))
    out = capsys.readouterr().out
    assert "5.00" in out
    assert "1 row(s) with no date" in out


# --- Options ---

def test_no_arguments_means_this_month():
    today = datetime.date.today()
    month, summary_only = parse_args([])
    assert month == (today.year, today.month)
    assert summary_only is False


def test_all_means_no_window():
    assert parse_args(["--all"]) == (None, False)


def test_summary_skips_the_prompts():
    assert parse_args(["--summary"])[1] is True
    assert parse_args(["-s"])[1] is True


def test_month_takes_a_month():
    assert parse_args(["--month", "2026-07"])[0] == (2026, 7)


def test_help_is_not_an_error():
    assert parse_args(["--help"]) is None
    assert parse_args(["-h"]) is None


@pytest.mark.parametrize("raw", ["2026-13", "2026-00", "07-2026", "julho", "2026", "", "1800-01"])
def test_months_that_are_not_months(raw):
    with pytest.raises(InvalidExpense):
        parse_month(raw)


def test_month_with_nothing_after_it_explains_itself():
    with pytest.raises(InvalidExpense, match="needs a value"):
        parse_args(["--month"])


def test_an_unknown_flag_is_not_ignored():
    with pytest.raises(InvalidExpense, match="Unknown option"):
        parse_args(["--evrything"])
