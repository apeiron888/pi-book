from decimal import Decimal
from datetime import date, datetime, timezone
from dataclasses import dataclass, field


@dataclass
class ExchangeRate:
    from_currency: str
    to_currency: str
    rate: Decimal
    date: date
    source: str = "manual"

    def convert(self, amount: Decimal) -> Decimal:
        return (amount * self.rate).quantize(Decimal("0.01"))


class ExchangeRateStore:
    def __init__(self):
        self._rates: dict[tuple[str, str, date], ExchangeRate] = {}

    def set_rate(self, rate: ExchangeRate) -> None:
        key = (rate.from_currency.upper(), rate.to_currency.upper(), rate.date)
        self._rates[key] = rate

    def get_rate(self, from_currency: str, to_currency: str, on_date: date | None = None) -> ExchangeRate | None:
        if on_date is None:
            on_date = datetime.now(timezone.utc).date()
        key = (from_currency.upper(), to_currency.upper(), on_date)
        return self._rates.get(key)

    def get_rate_or_raise(self, from_currency: str, to_currency: str, on_date: date | None = None) -> ExchangeRate:
        rate = self.get_rate(from_currency, to_currency, on_date)
        if rate is None:
            raise ValueError(f"No exchange rate found for {from_currency}->{to_currency} on {on_date or 'today'}")
        return rate

    def convert(self, amount: Decimal, from_currency: str, to_currency: str, on_date: date | None = None) -> Decimal:
        if from_currency.upper() == to_currency.upper():
            return amount
        rate = self.get_rate_or_raise(from_currency, to_currency, on_date)
        return rate.convert(amount)

    def clear(self) -> None:
        self._rates.clear()

    @property
    def count(self) -> int:
        return len(self._rates)
