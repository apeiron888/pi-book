import pytest
from decimal import Decimal
from src.reports.calculations import (
    compute_budget_variance,
    allocate_overhead,
    flag_suspicious_transactions,
    calculate_interest,
    validate_account_code,
    compute_dunning_penalty,
    normalize_currency_amount,
    generate_account_summary,
    split_transaction_amount,
    detect_round_trip_transactions,
    compute_depreciation,
    tiered_pricing,
    calculate_loan_payment,
)


class TestComputeBudgetVariance:
    def test_on_track(self):
        result = compute_budget_variance(Decimal("1000"), Decimal("1050"))
        assert result["status"] == "on_track"

    def test_over_budget(self):
        result = compute_budget_variance(Decimal("1000"), Decimal("1200"))
        assert result["status"] == "over_budget"

    def test_under_budget(self):
        result = compute_budget_variance(Decimal("1000"), Decimal("800"))
        assert result["status"] == "under_budget"

    def test_no_budget(self):
        result = compute_budget_variance(Decimal("0"), Decimal("100"))
        assert result["status"] == "no_budget"
        assert result["variance_pct"] is None


class TestAllocateOverhead:
    def test_allocates_proportionally(self):
        costs = {"rent": Decimal("1000")}
        drivers = {"eng": Decimal("50"), "mkt": Decimal("30"), "ops": Decimal("20")}
        result = allocate_overhead(costs, drivers)
        assert result["eng"] == Decimal("500")
        assert result["mkt"] == Decimal("300")
        assert result["ops"] == Decimal("200")

    def test_empty_drivers(self):
        assert allocate_overhead({"rent": Decimal("1000")}, {}) == {}

    def test_zero_total_driver(self):
        assert allocate_overhead({"rent": Decimal("1000")}, {"dept": Decimal("0")}) == {}


class TestFlagSuspiciousTransactions:
    def test_no_flags(self):
        txns = [{"amount": Decimal("100"), "entry_type": "debit"}]
        result = flag_suspicious_transactions(txns, {"max_amount": Decimal("10000")})
        assert result == []

    def test_exceeds_max(self):
        txns = [{"id": "T1", "amount": Decimal("50000")}]
        result = flag_suspicious_transactions(txns, {"max_amount": Decimal("10000")})
        assert len(result) == 1
        assert "exceeds_max_amount" in result[0]["reasons"]

    def test_currency_mismatch(self):
        txns = [{"id": "T1", "amount": Decimal("100"), "currency": "USD", "account_currency": "EUR"}]
        result = flag_suspicious_transactions(txns, {})
        assert len(result) == 1
        assert "currency_mismatch" in result[0]["reasons"]

    def test_multiple_reasons(self):
        txns = [{"id": "T1", "amount": Decimal("50000"), "is_weekend": True, "entry_type": "credit", "credit_score": 500}]
        result = flag_suspicious_transactions(txns, {"max_amount": Decimal("10000"), "min_credit_score": 600})
        assert len(result) == 1
        reasons = result[0]["reasons"]
        assert "exceeds_max_amount" in reasons
        assert "weekend_transaction" in reasons
        assert "low_credit_score" in reasons


class TestCalculateInterest:
    def test_simple_interest(self):
        result = calculate_interest(Decimal("1000"), Decimal("5"), 365)
        assert result == Decimal("50")

    def test_zero_principal(self):
        assert calculate_interest(Decimal("0"), Decimal("5"), 365) == Decimal("0")

    def test_zero_days(self):
        assert calculate_interest(Decimal("1000"), Decimal("5"), 0) == Decimal("0")

    def test_daily_compounding(self):
        result = calculate_interest(Decimal("1000"), Decimal("5"), 365, compounding="daily")
        assert result > Decimal("50")

    def test_negative_principal(self):
        with pytest.raises(ValueError, match="cannot be negative"):
            calculate_interest(Decimal("-100"), Decimal("5"), 30)

    def test_unknown_compounding(self):
        with pytest.raises(ValueError, match="Unknown compounding"):
            calculate_interest(Decimal("1000"), Decimal("5"), 30, compounding="weekly")


class TestValidateAccountCode:
    def test_valid_code(self):
        r = validate_account_code("1010")
        assert r["valid"] is True

    def test_empty(self):
        r = validate_account_code("")
        assert r["valid"] is False

    def test_non_digit(self):
        r = validate_account_code("10A0")
        assert r["valid"] is False

    def test_too_short(self):
        r = validate_account_code("123")
        assert r["valid"] is False

    def test_bad_prefix(self):
        r = validate_account_code("6010")
        assert r["valid"] is False


class TestComputeDunningPenalty:
    def test_no_penalty_for_current(self):
        assert compute_dunning_penalty(0, Decimal("1000")) == Decimal("0")

    def test_early_stage(self):
        p = compute_dunning_penalty(10, Decimal("1000"))
        assert p > Decimal("10")

    def test_mid_stage(self):
        p = compute_dunning_penalty(45, Decimal("1000"))
        assert p > Decimal("50")

    def test_late_stage(self):
        p = compute_dunning_penalty(120, Decimal("1000"))
        assert p > Decimal("120")


class TestNormalizeCurrencyAmount:
    def test_usd(self):
        result = normalize_currency_amount(Decimal("100.555"), "USD")
        assert result == Decimal("100.56")

    def test_jpy(self):
        result = normalize_currency_amount(Decimal("100.9"), "JPY")
        assert result == Decimal("101")

    def test_unknown_currency_defaults_to_2(self):
        result = normalize_currency_amount(Decimal("100.555"), "XYZ")
        assert result == Decimal("100.56")


class TestGenerateAccountSummary:
    def test_asset_account(self):
        accts = [{"code": "1010", "name": "Cash", "account_type": "asset", "beginning_balance": 1000, "total_debits": 500, "total_credits": 200}]
        result = generate_account_summary(accts, "2025-01-01", "2025-01-31")
        assert result[0]["ending_balance"] == Decimal("1300")

    def test_liability_account(self):
        accts = [{"code": "2010", "name": "Loan", "account_type": "liability", "beginning_balance": 5000, "total_debits": 1000, "total_credits": 2000}]
        result = generate_account_summary(accts, "2025-01-01", "2025-01-31")
        assert result[0]["ending_balance"] == Decimal("6000")


class TestSplitTransactionAmount:
    def test_equal_splits(self):
        result = split_transaction_amount(Decimal("100.00"), [Decimal("1"), Decimal("1"), Decimal("1")])
        assert len(result) == 3
        assert sum(result) == Decimal("100.00")

    def test_unequal_ratios(self):
        result = split_transaction_amount(Decimal("100.00"), [Decimal("1"), Decimal("3")])
        assert result[0] == Decimal("25.00")
        assert result[1] == Decimal("75.00")

    def test_single_ratio(self):
        result = split_transaction_amount(Decimal("50.00"), [Decimal("1")])
        assert result == [Decimal("50.00")]

    def test_empty_ratios(self):
        assert split_transaction_amount(Decimal("100.00"), []) == []

    def test_zero_ratios(self):
        with pytest.raises(ValueError, match="positive"):
            split_transaction_amount(Decimal("100.00"), [Decimal("0")])


class TestDetectRoundTripTransactions:
    def test_detects_round_trip(self):
        txns = [
            {"sender": "A", "recipient": "B", "timestamp": 1000},
            {"sender": "B", "recipient": "A", "timestamp": 1100},
        ]
        result = detect_round_trip_transactions(txns)
        assert len(result) == 2

    def test_no_round_trip_different_times(self):
        txns = [
            {"sender": "A", "recipient": "B", "timestamp": 1000},
            {"sender": "B", "recipient": "A", "timestamp": 5000},
        ]
        result = detect_round_trip_transactions(txns)
        assert result == []

    def test_empty_input(self):
        assert detect_round_trip_transactions([]) == []


class TestComputeDepreciation:
    def test_straight_line(self):
        result = compute_depreciation(Decimal("10000"), Decimal("1000"), 5)
        assert result["annual"] == Decimal("1800")
        assert result["method"] == "straight_line"

    def test_negative_cost(self):
        with pytest.raises(ValueError, match="Cost cannot be negative"):
            compute_depreciation(Decimal("-100"), Decimal("0"), 5)


class TestTieredPricing:
    def test_single_tier(self):
        tiers = [{"min": 0, "max": 100, "price": 10}]
        assert tiered_pricing(5, tiers) == Decimal("50")

    def test_multiple_tiers(self):
        tiers = [
            {"min": 0, "max": 10, "price": 10},
            {"min": 10, "max": float("inf"), "price": 8},
        ]
        assert tiered_pricing(15, tiers) == Decimal("140")

    def test_zero_quantity(self):
        assert tiered_pricing(0, [{"min": 0, "price": 10}]) == Decimal("0")

    def test_negative_quantity(self):
        with pytest.raises(ValueError, match="Quantity cannot be negative"):
            tiered_pricing(-1, [])


class TestCalculateLoanPayment:
    def test_zero_interest(self):
        result = calculate_loan_payment(Decimal("12000"), Decimal("0"), 12)
        assert result["monthly_payment"] == Decimal("1000.00")
        assert result["total_interest"] == Decimal("0.00")

    def test_positive_interest(self):
        result = calculate_loan_payment(Decimal("10000"), Decimal("6"), 12)
        assert result["monthly_payment"] > Decimal("0")
        assert result["total_interest"] > Decimal("0")

    def test_negative_principal(self):
        with pytest.raises(ValueError, match="Principal must be positive"):
            calculate_loan_payment(Decimal("-100"), Decimal("5"), 12)
