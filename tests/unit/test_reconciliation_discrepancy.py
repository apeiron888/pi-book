from decimal import Decimal
from datetime import date
import pytest

from src.reconciliation.discrepancy import Discrepancy, DiscrepancyType, classify_discrepancies


class TestDiscrepancyType:
    def test_constants(self):
        assert DiscrepancyType.MISSING_SOURCE == "missing_source"
        assert DiscrepancyType.MISSING_TARGET == "missing_target"
        assert DiscrepancyType.AMOUNT_MISMATCH == "amount_mismatch"
        assert DiscrepancyType.DUPLICATE_ENTRY == "duplicate_entry"
        assert DiscrepancyType.TIMING_DIFFERENCE == "timing_difference"


class TestDiscrepancyDataclass:
    def test_minimal(self):
        d = Discrepancy(type="test", description="desc")
        assert d.type == "test"
        assert d.description == "desc"
        assert d.source_amount is None
        assert d.target_amount is None
        assert d.difference is None
        assert d.source_date is None
        assert d.target_date is None
        assert d.reference is None

    def test_all_fields(self):
        d = Discrepancy(
            type=DiscrepancyType.AMOUNT_MISMATCH,
            description="Amount mismatch: source=100, target=90",
            source_amount=Decimal("100.00"),
            target_amount=Decimal("90.00"),
            difference=Decimal("10.00"),
            source_date=date(2025, 1, 1),
            target_date=date(2025, 1, 2),
            reference="INV-001",
        )
        assert d.type == DiscrepancyType.AMOUNT_MISMATCH
        assert d.source_amount == Decimal("100.00")
        assert d.target_amount == Decimal("90.00")
        assert d.difference == Decimal("10.00")
        assert d.source_date == date(2025, 1, 1)
        assert d.target_date == date(2025, 1, 2)
        assert d.reference == "INV-001"

    def test_default_factory(self):
        d = Discrepancy(type="test", description="desc")
        assert isinstance(d.difference, type(None))
        assert isinstance(d.source_amount, type(None))


class TestClassifyDiscrepancies:
    def test_no_matched_pairs(self):
        result = classify_discrepancies([])
        assert result == []

    def test_matching_amounts_no_discrepancy(self):
        result = classify_discrepancies([
            ({"amount": "100.00", "reference": "ref1"}, {"amount": "100.00", "reference": "ref1"})
        ])
        assert result == []

    def test_amount_mismatch_positive_difference(self):
        result = classify_discrepancies([
            ({"amount": "150.00", "reference": "ref1"}, {"amount": "100.00", "reference": "ref1"})
        ])
        assert len(result) == 1
        d = result[0]
        assert d.type == DiscrepancyType.AMOUNT_MISMATCH
        assert d.source_amount == Decimal("150.00")
        assert d.target_amount == Decimal("100.00")
        assert d.difference == Decimal("50.00")
        assert d.reference == "ref1"

    def test_amount_mismatch_negative_difference(self):
        result = classify_discrepancies([
            ({"amount": "50.00", "reference": "ref1"}, {"amount": "100.00", "reference": "ref1"})
        ])
        assert len(result) == 1
        d = result[0]
        assert d.type == DiscrepancyType.AMOUNT_MISMATCH
        assert d.source_amount == Decimal("50.00")
        assert d.target_amount == Decimal("100.00")
        assert d.difference == Decimal("-50.00")
        assert d.reference == "ref1"

    def test_missing_amount_defaults_zero(self):
        result = classify_discrepancies([
            ({"reference": "ref1"}, {"amount": "75.00", "reference": "ref1"})
        ])
        assert len(result) == 1
        d = result[0]
        assert d.type == DiscrepancyType.AMOUNT_MISMATCH
        assert d.source_amount == Decimal("0")
        assert d.target_amount == Decimal("75.00")
        assert d.difference == Decimal("-75.00")
        assert d.reference == "ref1"

    def test_reference_from_source_when_target_missing(self):
        result = classify_discrepancies([
            ({"amount": "100.00", "reference": "src-ref"}, {"amount": "90.00"})
        ])
        assert len(result) == 1
        d = result[0]
        assert d.reference == "src-ref"

    def test_reference_from_target_when_source_missing(self):
        result = classify_discrepancies([
            ({"amount": "100.00"}, {"amount": "90.00", "reference": "tgt-ref"})
        ])
        assert len(result) == 1
        d = result[0]
        assert d.reference == "tgt-ref"

    def test_reference_none_when_both_missing(self):
        result = classify_discrepancies([
            ({"amount": "100.00"}, {"amount": "90.00"})
        ])
        assert len(result) == 1
        d = result[0]
        assert d.reference is None

    def test_multiple_pairs(self):
        result = classify_discrepancies([
            ({"amount": "100.00"}, {"amount": "100.00"}),
            ({"amount": "200.00"}, {"amount": "180.00"}),
            ({"amount": "300.00"}, {"amount": "300.00"}),
        ])
        assert len(result) == 1
        assert result[0].difference == Decimal("20.00")

    def test_custom_amount_field(self):
        result = classify_discrepancies(
            [
                ({"value": "100.00"}, {"value": "90.00"}),
            ],
            amount_field="value",
        )
        assert len(result) == 1
        d = result[0]
        assert d.source_amount == Decimal("100.00")
        assert d.target_amount == Decimal("90.00")
        assert d.difference == Decimal("10.00")
