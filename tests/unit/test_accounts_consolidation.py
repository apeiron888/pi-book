from __future__ import annotations

from decimal import Decimal

import pytest

from src.accounts.consolidation import (
    ACCOUNT_TYPE_ORDER,
    AccountHierarchy,
    AccountNode,
    AccountTypeClassifier,
    CODE_PREFIX_MAP,
    consolidate_accounts,
    intercompany_eliminations,
    reorder_accounts,
)


# =============================================================================
# Helper factories
# =============================================================================

def make_node(
    account_id: str,
    code: str = "",
    name: str = "",
    account_type: str = "",
    parent_id: str | None = None,
) -> AccountNode:
    return AccountNode(
        account_id=account_id,
        code=code,
        name=name,
        account_type=account_type,
        parent_id=parent_id,
    )


def make_leaf(
    account_id: str,
    code: str = "",
    name: str = "",
    account_type: str = "",
    parent_id: str | None = None,
) -> AccountNode:
    return AccountNode(
        account_id=account_id,
        code=code,
        name=name,
        account_type=account_type,
        parent_id=parent_id,
        children=[],
    )


# =============================================================================
# AccountNode
# =============================================================================

class TestAccountNode:
    def test_is_leaf_returns_true_when_no_children(self) -> None:
        node = make_leaf("a")
        assert node.is_leaf() is True

    def test_is_leaf_returns_false_when_has_children(self) -> None:
        child = make_leaf("c")
        parent = AccountNode(
            account_id="p", code="", name="", account_type="", children=[child],
        )
        assert parent.is_leaf() is False

    def test_default_parent_id_is_none(self) -> None:
        node = make_leaf("x")
        assert node.parent_id is None

    def test_default_children_is_empty(self) -> None:
        node = AccountNode(account_id="x", code="c", name="n", account_type="t")
        assert node.children == []


# =============================================================================
# AccountHierarchy
# =============================================================================

class TestAccountHierarchyBuild:
    def test_empty_nodes_creates_no_roots(self) -> None:
        h = AccountHierarchy([])
        assert h._nodes == {}
        assert h._roots == []
        assert h.root_count == 0

    def test_single_root_node(self) -> None:
        n = make_leaf("a")
        h = AccountHierarchy([n])
        assert h._nodes["a"] is n
        assert h._roots == [n]
        assert h.root_count == 1

    def test_multiple_roots(self) -> None:
        a = make_leaf("a")
        b = make_leaf("b")
        h = AccountHierarchy([a, b])
        assert len(h._roots) == 2

    def test_parent_child_relationship(self) -> None:
        parent = make_node("p", parent_id=None)
        child = make_leaf("c", parent_id="p")
        h = AccountHierarchy([parent, child])
        assert h._roots == [parent]
        assert parent.children == [child]

    def test_orphan_node_parent_not_found_becomes_root(self) -> None:
        orphan = make_leaf("o", parent_id="nonexistent")
        h = AccountHierarchy([orphan])
        assert orphan in h._roots

    def test_orphan_node_parent_not_found_does_not_duplicate(self) -> None:
        orphan = make_leaf("o", parent_id="ghost")
        h = AccountHierarchy([orphan])
        assert len(h._roots) == 1


class TestAccountHierarchyFindLeaves:
    def test_from_root_single_leaf(self) -> None:
        leaf = make_leaf("a")
        h = AccountHierarchy([leaf])
        assert h.find_leaves() == [leaf]

    def test_from_root_multiple_leaves(self) -> None:
        gparent = make_node("gp", parent_id=None)
        parent = make_node("p", parent_id="gp")
        leaf_a = make_leaf("a", parent_id="p")
        leaf_b = make_leaf("b", parent_id="p")
        h = AccountHierarchy([gparent, parent, leaf_a, leaf_b])
        assert sorted(n.account_id for n in h.find_leaves()) == ["a", "b"]

    def test_from_specific_node(self) -> None:
        parent = make_node("p")
        leaf_a = make_leaf("a", parent_id="p")
        leaf_b = make_leaf("b", parent_id="p")
        other = make_leaf("c")
        h = AccountHierarchy([parent, leaf_a, leaf_b, other])
        leaves = h.find_leaves("p")
        assert sorted(n.account_id for n in leaves) == ["a", "b"]

    def test_raises_key_error_for_nonexistent_node(self) -> None:
        h = AccountHierarchy([])
        with pytest.raises(KeyError, match="not found"):
            h.find_leaves("missing")

    def test_returns_empty_when_no_roots(self) -> None:
        h = AccountHierarchy([])
        assert h.find_leaves() == []


class TestAccountHierarchyComputeDepth:
    def test_root_depth_zero(self) -> None:
        root = make_node("r")
        h = AccountHierarchy([root])
        assert h.compute_depth("r") == 0

    def test_child_depth_one(self) -> None:
        root = make_node("r")
        child = make_leaf("c", parent_id="r")
        h = AccountHierarchy([root, child])
        assert h.compute_depth("c") == 1

    def test_grandchild_depth_two(self) -> None:
        gp = make_node("gp")
        p = make_node("p", parent_id="gp")
        c = make_leaf("c", parent_id="p")
        h = AccountHierarchy([gp, p, c])
        assert h.compute_depth("c") == 2

    def test_raises_key_error_for_nonexistent_node(self) -> None:
        h = AccountHierarchy([])
        with pytest.raises(KeyError, match="not found"):
            h.compute_depth("missing")

    def test_broken_chain_stops_at_missing_parent(self) -> None:
        child = make_leaf("c", parent_id="ghost")
        h = AccountHierarchy([child])
        assert h.compute_depth("c") == 0


class TestAccountHierarchyTraversePreorder:
    def test_from_root_single_node(self) -> None:
        n = make_leaf("a")
        h = AccountHierarchy([n])
        assert [x.account_id for x in h.traverse_preorder()] == ["a"]

    def test_from_root_multi_level(self) -> None:
        gp = make_node("gp")
        p = make_node("p", parent_id="gp")
        c = make_leaf("c", parent_id="p")
        h = AccountHierarchy([gp, p, c])
        result = [x.account_id for x in h.traverse_preorder()]
        assert result == ["gp", "p", "c"]

    def test_multiple_roots(self) -> None:
        a = make_leaf("a")
        b = make_leaf("b")
        h = AccountHierarchy([a, b])
        result = [x.account_id for x in h.traverse_preorder()]
        assert result == ["b", "a"]

    def test_from_specific_node(self) -> None:
        gp = make_node("gp")
        p = make_node("p", parent_id="gp")
        c = make_leaf("c", parent_id="p")
        h = AccountHierarchy([gp, p, c])
        result = [x.account_id for x in h.traverse_preorder("p")]
        assert result == ["p", "c"]

    def test_raises_key_error_for_nonexistent_node(self) -> None:
        h = AccountHierarchy([])
        with pytest.raises(KeyError, match="not found"):
            h.traverse_preorder("missing")


class TestAccountHierarchyTraversePostorder:
    def test_from_root_single_node(self) -> None:
        n = make_leaf("a")
        h = AccountHierarchy([n])
        assert [x.account_id for x in h.traverse_postorder()] == ["a"]

    def test_from_root_multi_level(self) -> None:
        gp = make_node("gp")
        p = make_node("p", parent_id="gp")
        c = make_leaf("c", parent_id="p")
        h = AccountHierarchy([gp, p, c])
        result = [x.account_id for x in h.traverse_postorder()]
        assert result == ["c", "p", "gp"]

    def test_multiple_roots(self) -> None:
        a = make_leaf("a")
        b = make_leaf("b")
        h = AccountHierarchy([a, b])
        result = [x.account_id for x in h.traverse_postorder()]
        assert result == ["a", "b"]

    def test_from_specific_node(self) -> None:
        gp = make_node("gp")
        p = make_node("p", parent_id="gp")
        c = make_leaf("c", parent_id="p")
        h = AccountHierarchy([gp, p, c])
        result = [x.account_id for x in h.traverse_postorder("p")]
        assert result == ["c", "p"]

    def test_raises_key_error_for_nonexistent_node(self) -> None:
        h = AccountHierarchy([])
        with pytest.raises(KeyError, match="not found"):
            h.traverse_postorder("missing")


class TestAccountHierarchyGetSubtree:
    def test_delegates_to_preorder(self) -> None:
        gp = make_node("gp")
        p = make_node("p", parent_id="gp")
        c = make_leaf("c", parent_id="p")
        h = AccountHierarchy([gp, p, c])
        subtree = h.get_subtree("gp")
        assert [n.account_id for n in subtree] == ["gp", "p", "c"]

    def test_raises_key_error_for_nonexistent(self) -> None:
        h = AccountHierarchy([])
        with pytest.raises(KeyError, match="not found"):
            h.get_subtree("missing")

    def test_leaf_node_subtree(self) -> None:
        leaf = make_leaf("x")
        h = AccountHierarchy([leaf])
        assert [n.account_id for n in h.get_subtree("x")] == ["x"]


class TestAccountHierarchyFindByCode:
    def test_found(self) -> None:
        n = make_leaf("a", code="1000")
        h = AccountHierarchy([n])
        assert h.find_by_code("1000") is n

    def test_not_found_returns_none(self) -> None:
        h = AccountHierarchy([])
        assert h.find_by_code("9999") is None

    def test_returns_first_match(self) -> None:
        a = make_leaf("a", code="1000")
        b = make_leaf("b", code="1000")
        h = AccountHierarchy([a, b])
        assert h.find_by_code("1000") is a


class TestAccountHierarchyRootCount:
    def test_zero_roots(self) -> None:
        assert AccountHierarchy([]).root_count == 0

    def test_one_root(self) -> None:
        h = AccountHierarchy([make_leaf("a")])
        assert h.root_count == 1

    def test_multiple_roots(self) -> None:
        h = AccountHierarchy([make_leaf("a"), make_leaf("b")])
        assert h.root_count == 2


# =============================================================================
# consolidate_accounts
# =============================================================================

class TestConsolidateAccounts:
    def test_single_leaf_node(self) -> None:
        leaf = make_leaf("a")
        h = AccountHierarchy([leaf])
        result = consolidate_accounts(h, {"a": Decimal("100")})
        assert result == {"a": Decimal("100")}

    def test_parent_with_children_aggregates(self) -> None:
        p = make_node("p")
        a = make_leaf("a", parent_id="p")
        b = make_leaf("b", parent_id="p")
        h = AccountHierarchy([p, a, b])
        balances = {"a": Decimal("10"), "b": Decimal("20")}
        result = consolidate_accounts(h, balances)
        assert result == {"a": Decimal("10"), "b": Decimal("20"), "p": Decimal("30")}

    def test_missing_balance_defaults_to_zero(self) -> None:
        leaf = make_leaf("a")
        h = AccountHierarchy([leaf])
        result = consolidate_accounts(h, {})
        assert result == {"a": Decimal("0")}

    def test_missing_child_balance_uses_zero(self) -> None:
        p = make_node("p")
        a = make_leaf("a", parent_id="p")
        h = AccountHierarchy([p, a])
        result = consolidate_accounts(h, {"p": Decimal("5")})
        assert result["p"] == Decimal("5")

    def test_deep_nested_consolidation(self) -> None:
        gp = make_node("gp")
        p = make_node("p", parent_id="gp")
        a = make_leaf("a", parent_id="p")
        b = make_leaf("b", parent_id="p")
        c = make_leaf("c", parent_id="gp")
        h = AccountHierarchy([gp, p, a, b, c])
        balances = {"a": Decimal("1"), "b": Decimal("2"), "c": Decimal("3")}
        result = consolidate_accounts(h, balances)
        assert result["a"] == Decimal("1")
        assert result["b"] == Decimal("2")
        assert result["p"] == Decimal("3")
        assert result["c"] == Decimal("3")
        assert result["gp"] == Decimal("6")

    def test_empty_hierarchy(self) -> None:
        h = AccountHierarchy([])
        result = consolidate_accounts(h, {})
        assert result == {}


# =============================================================================
# intercompany_eliminations
# =============================================================================

class TestIntercompanyEliminations:
    def test_eliminates_cross_company_transaction(self) -> None:
        txn = {
            "amount": Decimal("1000"),
            "company_id": "A",
            "counterparty_company_id": "B",
            "account_code": "1000",
        }
        result = intercompany_eliminations([txn])
        assert len(result) == 1
        assert result[0]["amount"] == Decimal("0")
        assert result[0]["eliminated"] is True
        assert "Intercompany elimination" in result[0]["elimination_reason"]

    def test_does_not_eliminate_same_company(self) -> None:
        txn = {
            "amount": Decimal("500"),
            "company_id": "A",
            "counterparty_company_id": "A",
            "account_code": "2000",
        }
        result = intercompany_eliminations([txn])
        assert len(result) == 1
        assert result[0]["amount"] == Decimal("500")
        assert result[0].get("eliminated") is not True

    def test_missing_counterparty_not_eliminated(self) -> None:
        txn = {
            "amount": Decimal("300"),
            "company_id": "A",
            "account_code": "3000",
        }
        result = intercompany_eliminations([txn])
        assert len(result) == 1
        assert result[0]["amount"] == Decimal("300")

    def test_missing_company_id_not_eliminated(self) -> None:
        txn = {
            "amount": Decimal("100"),
            "counterparty_company_id": "B",
            "account_code": "4000",
        }
        result = intercompany_eliminations([txn])
        assert len(result) == 1
        assert result[0]["amount"] == Decimal("100")

    def test_both_missing_not_eliminated(self) -> None:
        txn = {"amount": Decimal("50"), "account_code": "5000"}
        result = intercompany_eliminations([txn])
        assert len(result) == 1
        assert result[0]["amount"] == Decimal("50")

    def test_custom_company_tag_key(self) -> None:
        txn = {
            "amount": Decimal("777"),
            "entity": "X",
            "counterparty_company_id": "Y",
            "account_code": "6000",
        }
        result = intercompany_eliminations([txn], company_tag_key="entity")
        assert result[0]["amount"] == Decimal("0")
        assert result[0]["eliminated"] is True

    def test_original_dict_not_mutated(self) -> None:
        txn = {
            "amount": Decimal("999"),
            "company_id": "A",
            "counterparty_company_id": "B",
            "account_code": "7000",
        }
        intercompany_eliminations([txn])
        assert txn["amount"] == Decimal("999")
        assert "eliminated" not in txn

    def test_empty_transaction_list(self) -> None:
        result = intercompany_eliminations([])
        assert result == []

    def test_mixed_eliminations(self) -> None:
        txns = [
            {"company_id": "A", "counterparty_company_id": "B", "amount": Decimal("100")},
            {"company_id": "A", "counterparty_company_id": "A", "amount": Decimal("200")},
            {"company_id": "B", "counterparty_company_id": "C", "amount": Decimal("300")},
            {"amount": Decimal("400")},
        ]
        result = intercompany_eliminations(txns)
        assert result[0]["amount"] == Decimal("0")
        assert result[1]["amount"] == Decimal("200")
        assert result[2]["amount"] == Decimal("0")
        assert result[3]["amount"] == Decimal("400")


# =============================================================================
# AccountTypeClassifier
# =============================================================================

class TestAccountTypeClassifierInit:
    def test_default_rules_match_code_prefix_map(self) -> None:
        clf = AccountTypeClassifier()
        for prefix, atype in CODE_PREFIX_MAP:
            assert (prefix, atype) in clf._rules

    def test_rules_sorted_by_prefix_length_descending(self) -> None:
        clf = AccountTypeClassifier()
        lengths = [len(p) for p, _ in clf._rules]
        assert lengths == sorted(lengths, reverse=True)

    def test_custom_rules_provided(self) -> None:
        rules = [("99", "asset"), ("9", "liability")]
        clf = AccountTypeClassifier(custom_rules=rules)
        assert clf._rules == [("99", "asset"), ("9", "liability")]


class TestAccountTypeClassifierClassify:
    def test_matches_single_digit_prefix(self) -> None:
        clf = AccountTypeClassifier()
        assert clf.classify("1000") == "asset"

    def test_matches_different_prefixes(self) -> None:
        clf = AccountTypeClassifier()
        assert clf.classify("2000") == "liability"
        assert clf.classify("3000") == "equity"

    def test_longer_prefix_wins(self) -> None:
        clf = AccountTypeClassifier(custom_rules=[("10", "income"), ("1", "asset")])
        assert clf.classify("1099") == "income"

    def test_no_match_returns_none(self) -> None:
        clf = AccountTypeClassifier(custom_rules=[])
        assert clf.classify("0000") is None

    def test_empty_code(self) -> None:
        clf = AccountTypeClassifier()
        assert clf.classify("") is None


class TestAccountTypeClassifierClassifyMany:
    def test_multiple_codes(self) -> None:
        clf = AccountTypeClassifier()
        result = clf.classify_many(["1000", "2000", "9999"])
        assert result == {
            "1000": "asset",
            "2000": "liability",
            "9999": "liability",
        }

    def test_mixed_results(self) -> None:
        clf = AccountTypeClassifier(custom_rules=[("1", "asset")])
        result = clf.classify_many(["100", "X001"])
        assert result == {"100": "asset", "X001": None}

    def test_empty_list(self) -> None:
        clf = AccountTypeClassifier()
        assert clf.classify_many([]) == {}


class TestAccountTypeClassifierAddRule:
    def test_adds_rule_correctly(self) -> None:
        clf = AccountTypeClassifier(custom_rules=[("1", "asset")])
        clf.add_rule("88", "income")
        assert ("88", "income") in clf._rules
        assert clf.classify("8800") == "income"

    def test_rules_remain_sorted_after_add(self) -> None:
        clf = AccountTypeClassifier(custom_rules=[("1", "asset")])
        clf.add_rule("100", "liability")
        lengths = [len(p) for p, _ in clf._rules]
        assert lengths == sorted(lengths, reverse=True)

    def test_raises_value_error_for_invalid_type(self) -> None:
        clf = AccountTypeClassifier()
        with pytest.raises(ValueError, match="Invalid account type"):
            clf.add_rule("99", "invalid_type")

    def test_adds_rule_with_valid_type_at_boundary(self) -> None:
        clf = AccountTypeClassifier()
        for prefix, t in [("99", "asset"), ("98", "liability"), ("97", "equity"), ("96", "income"), ("95", "expense")]:
            clf.add_rule(prefix, t)
        assert clf.classify("9500") == "expense"
        assert clf.classify("9600") == "income"
        assert clf.classify("9700") == "equity"


class TestAccountTypeClassifierRemoveRule:
    def test_removes_existing_rule_and_returns_true(self) -> None:
        clf = AccountTypeClassifier(custom_rules=[("1", "asset"), ("2", "liability")])
        result = clf.remove_rule("1")
        assert result is True
        assert clf.classify("1000") is None

    def test_returns_false_when_prefix_not_found(self) -> None:
        clf = AccountTypeClassifier(custom_rules=[("1", "asset")])
        result = clf.remove_rule("999")
        assert result is False

    def test_remove_all_rules(self) -> None:
        clf = AccountTypeClassifier(custom_rules=[("1", "asset")])
        clf.remove_rule("1")
        assert clf._rules == []

    def test_remove_does_not_affect_other_prefixes(self) -> None:
        clf = AccountTypeClassifier(custom_rules=[("10", "income"), ("1", "asset")])
        clf.remove_rule("10")
        assert clf.classify("1000") == "asset"


class TestAccountTypeClassifierRoundTrip:
    def test_add_then_remove_then_classify(self) -> None:
        clf = AccountTypeClassifier(custom_rules=[("1", "asset")])
        clf.add_rule("77", "income")
        assert clf.classify("7700") == "income"
        clf.remove_rule("77")
        assert clf.classify("7700") is None


# =============================================================================
# reorder_accounts
# =============================================================================

class TestReorderAccounts:
    def test_sorts_by_type_order_then_code(self) -> None:
        accounts = [
            {"code": "5000", "account_type": "expense"},
            {"code": "1000", "account_type": "asset"},
            {"code": "2000", "account_type": "asset"},
        ]
        result = reorder_accounts(accounts)
        assert [a["code"] for a in result] == ["1000", "2000", "5000"]

    def test_unknown_type_sorted_last(self) -> None:
        accounts = [
            {"code": "X001", "account_type": "unknown"},
            {"code": "1000", "account_type": "asset"},
        ]
        result = reorder_accounts(accounts)
        assert [a["code"] for a in result] == ["1000", "X001"]

    def test_empty_list(self) -> None:
        assert reorder_accounts([]) == []

    def test_custom_type_and_code_keys(self) -> None:
        accounts = [
            {"custom_type": "expense", "custom_code": "Z"},
            {"custom_type": "asset", "custom_code": "A"},
        ]
        result = reorder_accounts(accounts, type_key="custom_type", code_key="custom_code")
        assert [a["custom_code"] for a in result] == ["A", "Z"]

    def test_missing_type_key_defaults_code_99(self) -> None:
        accounts = [{"code": "1000"}]
        result = reorder_accounts(accounts)
        assert len(result) == 1

    def test_raises_value_error_on_bad_data(self) -> None:
        accounts = [
            {"account_type": "asset", "code": "a"},
            {"account_type": "asset", "code": 1},
        ]
        with pytest.raises(ValueError, match="Cannot sort accounts"):
            reorder_accounts(accounts)


class TestReorderAccountsACCOUNT_TYPE_ORDER:
    def test_all_known_types_have_expected_order(self) -> None:
        assert ACCOUNT_TYPE_ORDER["asset"] == 0
        assert ACCOUNT_TYPE_ORDER["liability"] == 1
        assert ACCOUNT_TYPE_ORDER["equity"] == 2
        assert ACCOUNT_TYPE_ORDER["income"] == 3
        assert ACCOUNT_TYPE_ORDER["expense"] == 4

    def test_unknown_type_defaults_to_99(self) -> None:
        accounts = [
            {"code": "B", "account_type": "asset"},
            {"code": "A", "account_type": "bogus"},
        ]
        result = reorder_accounts(accounts)
        assert result[0]["account_type"] == "asset"
        assert result[1]["account_type"] == "bogus"
