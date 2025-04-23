from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from src.reconciliation.matcher import MatchResult, UnmatchedItem, exact_amount_match, fuzzy_amount_match, reference_match


@dataclass
class ReconciliationResult:
    period_start: date
    period_end: date
    source_count: int
    target_count: int
    matched_count: int
    unmatched_count: int
    matches: list[MatchResult] = field(default_factory=list)
    unresolved: list[UnmatchedItem] = field(default_factory=list)
    source_total: Decimal = Decimal("0")
    target_total: Decimal = Decimal("0")
    matched_total: Decimal = Decimal("0")
    difference: Decimal = Decimal("0")


class ReconciliationEngine:
    def __init__(self):
        self._matchers = []

    def add_exact_matcher(self):
        self._matchers.append(("exact", exact_amount_match))
        return self

    def add_fuzzy_matcher(self, tolerance: Decimal = Decimal("0.01")):
        def matcher(src, tgt, **kw):
            return fuzzy_amount_match(src, tgt, tolerance=tolerance, **kw)
        self._matchers.append(("fuzzy", matcher))
        return self

    def add_reference_matcher(self, source_ref: str = "reference", target_ref: str = "reference"):
        def matcher(src, tgt, **kw):
            return reference_match(src, tgt, source_ref_field=source_ref, target_ref_field=target_ref, **kw)
        self._matchers.append(("reference", matcher))
        return self

    def reconcile(
        self,
        source_items: list[dict],
        target_items: list[dict],
        period_start: date,
        period_end: date,
        amount_field: str = "amount",
        id_field: str = "id",
    ) -> ReconciliationResult:
        remaining_sources = list(source_items)
        remaining_targets = list(target_items)
        all_matches: list[MatchResult] = []
        all_unresolved: list[UnmatchedItem] = []

        for name, matcher in self._matchers:
            if not remaining_sources or not remaining_targets:
                break
            matches, unresolved = matcher(
                remaining_sources, remaining_targets,
                amount_field=amount_field, id_field=id_field,
            )
            all_matches.extend(matches)
            matched_src_ids = {m.source_id for m in matches}
            matched_tgt_ids = {m.target_id for m in matches}
            remaining_sources = [s for s in remaining_sources if s[id_field] not in matched_src_ids]
            remaining_targets = [t for t in remaining_targets if t[id_field] not in matched_tgt_ids]

        for src in remaining_sources:
            all_unresolved.append(UnmatchedItem(
                item_id=src[id_field], direction="source",
                amount=Decimal(str(src.get(amount_field, 0))),
                reason="No match after all strategies",
            ))
        for tgt in remaining_targets:
            all_unresolved.append(UnmatchedItem(
                item_id=tgt[id_field], direction="target",
                amount=Decimal(str(tgt.get(amount_field, 0))),
                reason="No match after all strategies",
            ))

        source_total = sum(Decimal(str(s.get(amount_field, 0))) for s in source_items)
        target_total = sum(Decimal(str(t.get(amount_field, 0))) for t in target_items)

        return ReconciliationResult(
            period_start=period_start,
            period_end=period_end,
            source_count=len(source_items),
            target_count=len(target_items),
            matched_count=len(all_matches),
            unmatched_count=len(all_unresolved),
            matches=all_matches,
            unresolved=all_unresolved,
            source_total=source_total,
            target_total=target_total,
            difference=source_total - target_total,
        )
