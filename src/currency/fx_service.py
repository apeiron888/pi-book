from decimal import Decimal
from datetime import date, datetime, timezone

from src.currency.money import Money
from src.currency.exchange_rate import ExchangeRateStore


class FxService:
    def __init__(self, store: ExchangeRateStore | None = None):
        self._store = store or ExchangeRateStore()

    @property
    def store(self) -> ExchangeRateStore:
        return self._store

    def convert(self, money: Money, target_currency: str, on_date: date | None = None) -> Money:
        if money.currency.upper() == target_currency.upper():
            return money
        rate = self._store.get_rate_or_raise(money.currency, target_currency, on_date)
        converted = rate.convert(money.amount)
        return Money(converted, target_currency.upper())

    def calculate_settlement(self, amount: Decimal, from_currency: str, to_currency: str, on_date: date | None = None) -> Money:
        if on_date is None:
            on_date = datetime.now(timezone.utc).date()
        converted = self._store.convert(amount, from_currency, to_currency, on_date)
        return Money(converted, to_currency.upper())
