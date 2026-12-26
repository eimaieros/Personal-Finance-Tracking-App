"""The one thing this program stores."""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

# The ledger stores these names, so renaming one orphans the rows that have it.
CATEGORIES: tuple[str, ...] = (
    "Various",
    "Leisure",
    "Transport",
    "Restaurants",
    "Clothing",
    "Supermarket",
)

CENT = Decimal("0.01")


class InvalidExpense(ValueError):
    """Raised when a value cannot be an expense, with a message for a human."""


@dataclass(frozen=True)
class Expense:
    """One line of spending."""

    name: str
    category: str
    amount: Decimal

    # None for a row from before the ledger had dates. It counts for --all, and
    # for no month.
    date: datetime.date | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise InvalidExpense("An expense needs a name.")
        if self.category not in CATEGORIES:
            raise InvalidExpense(
                f"Unknown category {self.category!r}. "
                f"Expected one of: {', '.join(CATEGORIES)}."
            )
        amount = normalise_amount(self.amount)
        if amount <= 0:
            raise InvalidExpense("An amount has to be greater than zero.")
        object.__setattr__(self, "amount", amount)

    def __repr__(self) -> str:
        when = f", {self.date.isoformat()}" if self.date else ""
        return f"<Expense: {self.name}, {self.category}, {self.amount:.2f} EUR{when}>"


def normalise_amount(value: object) -> Decimal:
    """A positive amount of money, rounded to the cent.

    A float is read the way it prints, so 0.1 + 0.2 is 0.30."""
    if isinstance(value, bool):
        raise InvalidExpense("An amount has to be a number.")
    try:
        amount = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise InvalidExpense("An amount has to be a number.") from None
    if not amount.is_finite():
        raise InvalidExpense("An amount has to be greater than zero.")
    try:
        amount = amount.quantize(CENT, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        raise InvalidExpense("An amount is too large.") from None
    if amount <= 0:
        raise InvalidExpense("An amount has to be greater than zero.")
    return amount


def parse_amount(raw: str) -> Decimal:
    """An amount as people type it: 25,50 or 25.50, 1.234,56 or 1,234.56, 25,50 €.

    "1.234" is refused. In Portugal that is a thousand and something, elsewhere it is
    1 and a bit, and a wrong guess would go into the ledger without a sound."""
    # \s has the spaces that don't break too. A bank's website is full of them.
    cleaned = re.sub(r"\s|€|EUR", "", raw, flags=re.IGNORECASE)

    if re.fullmatch(r"[1-9]\d{0,2}[.,]\d{3}", cleaned):
        whole = cleaned.replace(".", "").replace(",", "")
        raise InvalidExpense(f"{raw.strip()!r} could be read two ways. Type {whole} if it is that much.")
    if "," in cleaned and "." in cleaned:
        # The separator that comes last is the decimal one.
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")

    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        raise InvalidExpense(f"{raw!r} is not a number.") from None
    return normalise_amount(value)


def parse_date(raw: str) -> datetime.date | None:
    """The date of a row, or None: the first version of the ledger had no dates."""
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        return datetime.date.fromisoformat(raw)
    except ValueError:
        return None
