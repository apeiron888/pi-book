from dataclasses import dataclass
from decimal import Decimal
from typing import Any


@dataclass
class MatchResult:
    source_id: str
    target_id: str
    score: float
    matched_by: str


@dataclass
class UnmatchedItem:
    item_id: str
    direction: str
    amount: Decimal
    reason: str


def exact_amount_match(source_items: list[dict], target_items: list[dict], amount_field: str = "amount", id_field: str = "id", **kwargs) -> tuple[list[MatchResult], list[UnmatchedItem]]:
    matches: list[MatchResult] = []
    unmatched_sources: list[dict] = list(source_items)
    unmatched_targets: list[dict] = list(target_items)

    for src in list(unmatched_sources):
        src_amount = Decimal(str(src.get(amount_field, 0)))
        for tgt in list(unmatched_targets):
            tgt_amount = Decimal(str(tgt.get(amount_field, 0)))
            if src_amount == tgt_amount:
                matches.append(MatchResult(
                    source_id=src[id_field],
                    target_id=tgt[id_field],
                    score=1.0,
                    matched_by="exact_amount",
                ))
                unmatched_sources.remove(src)
                unmatched_targets.remove(tgt)
                break

    unresolved = []
    for src in unmatched_sources:
        unresolved.append(UnmatchedItem(
            item_id=src[id_field],
            direction="source",
            amount=Decimal(str(src.get(amount_field, 0))),
            reason="No matching target found",
        ))
    for tgt in unmatched_targets:
        unresolved.append(UnmatchedItem(
            item_id=tgt[id_field],
            direction="target",
            amount=Decimal(str(tgt.get(amount_field, 0))),
            reason="No matching source found",
        ))

    return matches, unresolved


def fuzzy_amount_match(source_items: list[dict], target_items: list[dict], tolerance: Decimal = Decimal("0.01"), amount_field: str = "amount", id_field: str = "id", **kwargs) -> tuple[list[MatchResult], list[UnmatchedItem]]:
    matches, unmatched_src, unmatched_tgt = [], list(source_items), list(target_items)

    for src in list(unmatched_src):
        src_amount = Decimal(str(src.get(amount_field, 0)))
        best_match = None
        best_diff = tolerance

        for tgt in list(unmatched_tgt):
            tgt_amount = Decimal(str(tgt.get(amount_field, 0)))
            diff = abs(src_amount - tgt_amount)
            if diff <= best_diff:
                best_diff = diff
                best_match = tgt

        if best_match:
            score = 1.0 - (float(best_diff) / max(float(src_amount), float(best_match.get(amount_field, 1)), 1))
            matches.append(MatchResult(
                source_id=src[id_field],
                target_id=best_match[id_field],
                score=max(0.0, score),
                matched_by="fuzzy_amount",
            ))
            unmatched_src.remove(src)
            unmatched_tgt.remove(best_match)

    unresolved = []
    for src in unmatched_src:
        unresolved.append(UnmatchedItem(item_id=src[id_field], direction="source", amount=Decimal(str(src.get(amount_field, 0))), reason="No fuzzy match"))
    for tgt in unmatched_tgt:
        unresolved.append(UnmatchedItem(item_id=tgt[id_field], direction="target", amount=Decimal(str(tgt.get(amount_field, 0))), reason="No fuzzy match"))

    return matches, unresolved


def reference_match(source_items: list[dict], target_items: list[dict], source_ref_field: str = "reference", target_ref_field: str = "reference", id_field: str = "id", **kwargs) -> tuple[list[MatchResult], list[UnmatchedItem]]:
    matches = []
    target_by_ref: dict[str, dict] = {}
    for tgt in target_items:
        ref = tgt.get(target_ref_field)
        if ref:
            target_by_ref[ref] = tgt

    unmatched_sources = []
    for src in source_items:
        ref = src.get(source_ref_field)
        if ref and ref in target_by_ref:
            tgt = target_by_ref[ref]
            matches.append(MatchResult(
                source_id=src[id_field],
                target_id=tgt[id_field],
                score=1.0,
                matched_by="reference",
            ))
            del target_by_ref[ref]
        else:
            unmatched_sources.append(src)

    unmatched_targets = list(target_by_ref.values())
    unresolved = []
    for src in unmatched_sources:
        unresolved.append(UnmatchedItem(item_id=src[id_field], direction="source", amount=Decimal(str(src.get("amount", 0))), reason="No reference match"))
    for tgt in unmatched_targets:
        unresolved.append(UnmatchedItem(item_id=tgt[id_field], direction="target", amount=Decimal(str(tgt.get("amount", 0))), reason="No reference match"))

    return matches, unresolved
