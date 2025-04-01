from decimal import Decimal
from datetime import date
from dataclasses import dataclass, field


@dataclass
class RunningTotalEntry:
    date: date
    amount: Decimal
    running_total: Decimal
    label: str | None = None


class RunningTotalsCalculator:
    def __init__(self):
        self._entries: list[dict] = []

    def add(self, entry_date: date, amount: Decimal, label: str | None = None) -> None:
        self._entries.append({"date": entry_date, "amount": amount, "label": label})

    def calculate(self, sort_ascending: bool = True) -> list[RunningTotalEntry]:
        sorted_entries = sorted(self._entries, key=lambda e: e["date"], reverse=not sort_ascending)
        running = Decimal("0")
        results = []
        for entry in sorted_entries:
            running += entry["amount"]
            results.append(RunningTotalEntry(
                date=entry["date"],
                amount=entry["amount"],
                running_total=running,
                label=entry.get("label"),
            ))
        return results

    def reset(self) -> None:
        self._entries.clear()

    @property
    def count(self) -> int:
        return len(self._entries)

    @property
    def total(self) -> Decimal:
        return sum((e["amount"] for e in self._entries), Decimal("0"))
