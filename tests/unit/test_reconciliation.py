import pytest
from decimal import Decimal
from datetime import date

from src.reconciliation.matcher import exact_amount_match, fuzzy_amount_match, reference_match
from src.reconciliation.reconciliation_engine import ReconciliationEngine


class TestExactMatcher:
    def test_exact_match(self):
        source = [{"id": "s1", "amount": 100}, {"id": "s2", "amount": 200}]
        target = [{"id": "t1", "amount": 100}, {"id": "t2", "amount": 200}]
        matches, unresolved = exact_amount_match(source, target)
        assert len(matches) == 2
        assert len(unresolved) == 0

    def test_partial_match(self):
        source = [{"id": "s1", "amount": 100}, {"id": "s2", "amount": 999}]
        target = [{"id": "t1", "amount": 100}]
        matches, unresolved = exact_amount_match(source, target)
        assert len(matches) == 1
        assert len(unresolved) == 1


class TestFuzzyMatcher:
    def test_fuzzy_match_within_tolerance(self):
        source = [{"id": "s1", "amount": 100.01}]
        target = [{"id": "t1", "amount": 100.00}]
        matches, unresolved = fuzzy_amount_match(source, target, tolerance=Decimal("0.02"))
        assert len(matches) == 1
        assert len(unresolved) == 0

    def test_fuzzy_match_outside_tolerance(self):
        source = [{"id": "s1", "amount": 100.50}]
        target = [{"id": "t1", "amount": 100.00}]
        matches, unresolved = fuzzy_amount_match(source, target, tolerance=Decimal("0.01"))
        assert len(matches) == 0
        assert len(unresolved) == 2  # one source + one target unmatched


class TestReferenceMatcher:
    def test_reference_match(self):
        source = [{"id": "s1", "reference": "INV-001", "amount": 100}]
        target = [{"id": "t1", "reference": "INV-001", "amount": 100}]
        matches, unresolved = reference_match(source, target)
        assert len(matches) == 1
        assert len(unresolved) == 0

    def test_reference_no_match(self):
        source = [{"id": "s1", "reference": "INV-001", "amount": 100}]
        target = [{"id": "t1", "reference": "INV-002", "amount": 100}]
        matches, unresolved = reference_match(source, target)
        assert len(matches) == 0


class TestReconciliationEngine:
    def test_engine_with_multiple_matchers(self):
        engine = ReconciliationEngine()
        engine.add_reference_matcher()
        engine.add_exact_matcher()

        source = [
            {"id": "s1", "reference": "INV-001", "amount": 100},
            {"id": "s2", "amount": 200},
        ]
        target = [
            {"id": "t1", "reference": "INV-001", "amount": 100},
            {"id": "t2", "amount": 200},
        ]

        result = engine.reconcile(source, target, date(2025, 1, 1), date(2025, 1, 31))
        assert result.matched_count == 2
        assert result.unmatched_count == 0
        assert result.source_total == Decimal("300")
        assert result.target_total == Decimal("300")

    def test_engine_with_gap(self):
        engine = ReconciliationEngine()
        engine.add_exact_matcher()

        source = [{"id": "s1", "amount": 100}, {"id": "s2", "amount": 999}]
        target = [{"id": "t1", "amount": 100}]

        result = engine.reconcile(source, target, date(2025, 1, 1), date(2025, 1, 31))
        assert result.matched_count == 1
        assert result.unmatched_count == 1
        assert result.difference == Decimal("999")
