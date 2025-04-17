import pytest
from decimal import Decimal, ROUND_HALF_UP
from src.currency.money import Money


class TestMoneyOperations:
    def test_neg_amount(self):
        m = Money(Decimal("-50"), "USD")
        assert m.amount == Decimal("-50")

    def test_mul_by_int(self):
        m = Money(Decimal("10"), "USD")
        assert (m * 3).amount == Decimal("30")

    def test_mul_by_float(self):
        m = Money(Decimal("10"), "USD")
        assert (m * 1.5).amount == Decimal("15.0")

    def test_add_preserves_immutability(self):
        a = Money(Decimal("10"), "USD")
        b = Money(Decimal("20"), "USD")
        c = a + b
        assert a.amount == Decimal("10")
        assert b.amount == Decimal("20")
        assert c.amount == Decimal("30")

    def test_round_two_decimals(self):
        m = Money(Decimal("10.456"), "USD")
        assert m.round(2).amount == Decimal("10.46")
