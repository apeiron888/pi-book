from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any


ACCOUNT_TYPE_ORDER = {
    "asset": 0,
    "liability": 1,
    "equity": 2,
    "income": 3,
    "expense": 4,
}

CODE_PREFIX_MAP: list[tuple[str, str]] = [
    ("1", "asset"),
    ("2", "liability"),
    ("3", "equity"),
    ("4", "income"),
    ("5", "expense"),
    ("6", "expense"),
    ("7", "income"),
    ("8", "income"),
    ("9", "liability"),
]


@dataclass
class AccountNode:
    account_id: str
    code: str
    name: str
    account_type: str
    parent_id: str | None = None
    children: list[AccountNode] = field(default_factory=list)

    def is_leaf(self) -> bool:
        return len(self.children) == 0


class AccountHierarchy:
    def __init__(self, nodes: list[AccountNode]) -> None:
        self._nodes: dict[str, AccountNode] = {}
        self._roots: list[AccountNode] = []
        self._build(nodes)

    def _build(self, nodes: list[AccountNode]) -> None:
        for node in nodes:
            self._nodes[node.account_id] = node
        children_map: dict[str | None, list[AccountNode]] = defaultdict(list)
        for node in nodes:
            children_map[node.parent_id].append(node)
        for parent_id, child_list in children_map.items():
            if parent_id is None:
                self._roots = child_list
            else:
                parent_node = self._nodes.get(parent_id)
                if parent_node is not None:
                    parent_node.children = child_list
                else:
                    self._roots.append(node)

    @property
    def root_count(self) -> int:
        return len(self._roots)

    def find_leaves(self, node_id: str | None = None) -> list[AccountNode]:
        if node_id is not None:
            start = self._nodes.get(node_id)
            if start is None:
                raise KeyError(f"Node {node_id} not found in hierarchy")
            stack = [start]
        else:
            stack = list(self._roots)
        leaves: list[AccountNode] = []
        while stack:
            current = stack.pop()
            if current.is_leaf():
                leaves.append(current)
            else:
                stack.extend(current.children)
        return leaves

    def compute_depth(self, node_id: str) -> int:
        node = self._nodes.get(node_id)
        if node is None:
            raise KeyError(f"Node {node_id} not found in hierarchy")
        depth = 0
        current = node
        while current.parent_id is not None:
            current = self._nodes.get(current.parent_id)
            if current is None:
                break
            depth += 1
        return depth

    def traverse_preorder(self, node_id: str | None = None) -> list[AccountNode]:
        if node_id is not None:
            start = self._nodes.get(node_id)
            if start is None:
                raise KeyError(f"Node {node_id} not found in hierarchy")
            roots = [start]
        else:
            roots = self._roots
        result: list[AccountNode] = []
        stack = list(roots)
        while stack:
            node = stack.pop()
            result.append(node)
            stack.extend(reversed(node.children))
        return result

    def traverse_postorder(self, node_id: str | None = None) -> list[AccountNode]:
        if node_id is not None:
            start = self._nodes.get(node_id)
            if start is None:
                raise KeyError(f"Node {node_id} not found in hierarchy")
            roots = [start]
        else:
            roots = self._roots
        result: list[AccountNode] = []
        stack: list[tuple[AccountNode, bool]] = [(r, False) for r in reversed(roots)]
        while stack:
            node, visited = stack.pop()
            if visited:
                result.append(node)
            else:
                stack.append((node, True))
                for child in reversed(node.children):
                    stack.append((child, False))
        return result

    def get_subtree(self, node_id: str) -> list[AccountNode]:
        return self.traverse_preorder(node_id)

    def find_by_code(self, code: str) -> AccountNode | None:
        for node in self._nodes.values():
            if node.code == code:
                return node
        return None


def consolidate_accounts(
    hierarchy: AccountHierarchy,
    balances: dict[str, Decimal],
) -> dict[str, Decimal]:
    consolidated: dict[str, Decimal] = {}
    postorder = hierarchy.traverse_postorder()
    for node in postorder:
        if node.is_leaf():
            consolidated[node.account_id] = balances.get(node.account_id, Decimal("0"))
        else:
            total = balances.get(node.account_id, Decimal("0"))
            for child in node.children:
                total += consolidated.get(child.account_id, Decimal("0"))
            consolidated[node.account_id] = total
    return consolidated


def intercompany_eliminations(
    transactions: list[dict[str, Any]],
    company_tag_key: str = "company_id",
) -> list[dict[str, Any]]:
    eliminated: list[dict[str, Any]] = []
    eliminations_log: list[dict[str, Any]] = []
    for txn in transactions:
        from_company = txn.get(company_tag_key)
        counterparty_company = txn.get("counterparty_company_id")
        if from_company is not None and counterparty_company is not None and from_company != counterparty_company:
            eliminated_txn = {k: v for k, v in txn.items()}
            eliminated_txn["amount"] = Decimal("0")
            eliminated_txn["eliminated"] = True
            eliminated_txn["elimination_reason"] = (
                f"Intercompany elimination between {from_company} and {counterparty_company}"
            )
            eliminated.append(eliminated_txn)
            eliminations_log.append({
                "original_amount": txn.get("amount", Decimal("0")),
                "from_company": from_company,
                "to_company": counterparty_company,
                "account_code": txn.get("account_code"),
            })
        else:
            eliminated.append(txn)
    return eliminated


class AccountTypeClassifier:
    def __init__(self, custom_rules: list[tuple[str, str]] | None = None) -> None:
        self._rules: list[tuple[str, str]] = custom_rules or CODE_PREFIX_MAP
        self._rules.sort(key=lambda x: len(x[0]), reverse=True)

    def classify(self, code: str) -> str | None:
        for prefix, account_type in self._rules:
            if code.startswith(prefix):
                return account_type
        return None

    def classify_many(self, codes: list[str]) -> dict[str, str | None]:
        return {code: self.classify(code) for code in codes}

    def add_rule(self, prefix: str, account_type: str) -> None:
        valid_types = {"asset", "liability", "equity", "income", "expense"}
        if account_type not in valid_types:
            raise ValueError(f"Invalid account type: {account_type}. Must be one of {valid_types}")
        self._rules.append((prefix, account_type))
        self._rules.sort(key=lambda x: len(x[0]), reverse=True)

    def remove_rule(self, prefix: str) -> bool:
        before = len(self._rules)
        self._rules = [(p, t) for p, t in self._rules if p != prefix]
        return len(self._rules) < before


def reorder_accounts(
    accounts: list[dict[str, Any]],
    type_key: str = "account_type",
    code_key: str = "code",
) -> list[dict[str, Any]]:
    def sort_key(acct: dict[str, Any]) -> tuple[int, str]:
        atype = acct.get(type_key, "")
        type_order = ACCOUNT_TYPE_ORDER.get(atype, 99)
        code = acct.get(code_key, "")
        return (type_order, code)

    try:
        return sorted(accounts, key=sort_key)
    except (TypeError, KeyError) as e:
        raise ValueError(f"Cannot sort accounts: {e}")
