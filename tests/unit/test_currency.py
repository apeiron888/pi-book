import pytest
from decimal import Decimal
from datetime import date

from src.currency.money import Money
from src.currency.exchange_rate import ExchangeRate, ExchangeRateStore
from src.currency.fx_service import FxService


class TestMoney:
    def test_create(self):
        m = Money(Decimal("100.50"), "USD")
        assert m.amount == Decimal("100.50")
        assert m.currency == "USD"

    def test_add_same_currency(self):
        a = Money(Decimal("10"), "USD")
        b = Money(Decimal("20"), "USD")
        assert (a + b).amount == Decimal("30")

    def test_add_different_currency_raises(self):
        a = Money(Decimal("10"), "USD")
        b = Money(Decimal("10"), "EUR")
        with pytest.raises(ValueError, match="Cannot add"):
            a + b

    def test_subtract(self):
        a = Money(Decimal("30"), "USD")
        b = Money(Decimal("10"), "USD")
        assert (a - b).amount == Decimal("20")

    def test_multiply(self):
        m = Money(Decimal("10"), "USD")
        result = m * Decimal("3")
        assert result.amount == Decimal("30")

    def test_negate(self):
        m = Money(Decimal("100"), "USD")
        assert (-m).amount == Decimal("-100")

    def test_round(self):
        m = Money(Decimal("10.567"), "USD")
        assert m.round(2).amount == Decimal("10.57")

    def test_to_cents(self):
        m = Money(Decimal("10.50"), "USD")
        assert m.to_cents() == 1050

    def test_from_cents(self):
        m = Money.from_cents(1050, "USD")
        assert m.amount == Decimal("10.50")

    def test_zero(self):
        m = Money.zero("USD")
        assert m.amount == Decimal("0")

    def test_str(self):
        m = Money(Decimal("10.50"), "USD")
        assert str(m) == "USD 10.50"

    def test_equality(self):
        a = Money(Decimal("10"), "USD")
        b = Money(Decimal("10"), "USD")
        c = Money(Decimal("10"), "EUR")
        assert a == b
        assert a != c


class TestExchangeRate:
    def test_convert(self):
        rate = ExchangeRate("USD", "EUR", Decimal("0.85"), date(2025, 1, 1))
        result = rate.convert(Decimal("100"))
        assert result == Decimal("85.00")


class TestExchangeRateStore:
    def test_set_and_get(self):
        store = ExchangeRateStore()
        rate = ExchangeRate("USD", "EUR", Decimal("0.85"), date(2025, 1, 1))
        store.set_rate(rate)
        retrieved = store.get_rate("USD", "EUR", date(2025, 1, 1))
        assert retrieved is not None
        assert retrieved.rate == Decimal("0.85")

    def test_get_rate_missing(self):
        store = ExchangeRateStore()
        assert store.get_rate("USD", "GBP", date(2025, 1, 1)) is None

    def test_get_rate_or_raise(self):
        store = ExchangeRateStore()
        with pytest.raises(ValueError):
            store.get_rate_or_raise("USD", "GBP")

    def test_convert_same_currency(self):
        store = ExchangeRateStore()
        result = store.convert(Decimal("100"), "USD", "USD")
        assert result == Decimal("100")

    def test_count(self):
        store = ExchangeRateStore()
        store.set_rate(ExchangeRate("USD", "EUR", Decimal("0.85"), date(2025, 1, 1)))
        assert store.count == 1


class TestFxService:
    def test_convert(self):
        store = ExchangeRateStore()
        store.set_rate(ExchangeRate("USD", "EUR", Decimal("0.85"), date(2025, 1, 1)))
        fx = FxService(store)
        result = fx.convert(Money(Decimal("100"), "USD"), "EUR", date(2025, 1, 1))
        assert result.currency == "EUR"
        assert result.amount == Decimal("85.00")

    def test_convert_same_currency(self):
        fx = FxService()
        result = fx.convert(Money(Decimal("100"), "USD"), "USD")
        assert result.amount == Decimal("100")
