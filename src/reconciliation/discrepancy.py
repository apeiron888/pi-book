from dataclasses import dataclass
from decimal import Decimal
from datetime import date


class DiscrepancyType:
    MISSING_SOURCE = "missing_source"
    MISSING_TARGET = "missing_target"
    AMOUNT_MISMATCH = "amount_mismatch"
    DUPLICATE_ENTRY = "duplicate_entry"
    TIMING_DIFFERENCE = "timing_difference"


@dataclass
class Discrepancy:
    type: str
    description: str
    source_amount: Decimal | None = None
    target_amount: Decimal | None = None
    difference: Decimal | None = None
    source_date: date | None = None
    target_date: date | None = None
    reference: str | None = None


def classify_discrepancies(matched_pairs: list[tuple[dict, dict]], amount_field: str = "amount") -> list[Discrepancy]:
    discrepancies = []
    for src, tgt in matched_pairs:
        src_amt = Decimal(str(src.get(amount_field, 0)))
        tgt_amt = Decimal(str(tgt.get(amount_field, 0)))
        if src_amt != tgt_amt:
            discrepancies.append(Discrepancy(
                type=DiscrepancyType.AMOUNT_MISMATCH,
                description=f"Amount mismatch: source={src_amt}, target={tgt_amt}",
                source_amount=src_amt,
                target_amount=tgt_amt,
                difference=src_amt - tgt_amt,
                reference=src.get("reference") or tgt.get("reference"),
            ))
    return discrepancies
