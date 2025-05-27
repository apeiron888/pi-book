import pytest
from unittest.mock import MagicMock, Mock

from src.search.sort_builder import apply_sort


class FakeColumn:
    def __init__(self, name):
        self.name = name

    def desc(self):
        return f"DESC:{self.name}"

    def asc(self):
        return f"ASC:{self.name}"


class ModelWithCreatedAt:
    created_at = FakeColumn("created_at")
    id = FakeColumn("id")
    amount = FakeColumn("amount")
    uuid = FakeColumn("uuid")


class ModelWithoutCreatedAt:
    id = FakeColumn("id")
    uuid = FakeColumn("uuid")


class TestApplySort:
    def test_sort_by_desc_default(self):
        query = MagicMock()
        query.order_by.return_value = query

        result = apply_sort(query, ModelWithCreatedAt, "amount", sort_desc=True)
        query.order_by.assert_called_once_with("DESC:amount", "DESC:id")
        assert result is query

    def test_sort_by_asc(self):
        query = MagicMock()
        query.order_by.return_value = query

        result = apply_sort(query, ModelWithCreatedAt, "amount", sort_desc=False)
        query.order_by.assert_called_once_with("ASC:amount", "ASC:id")

    def test_sort_by_none_uses_created_at_desc(self):
        query = MagicMock()
        query.order_by.return_value = query

        result = apply_sort(query, ModelWithCreatedAt, None)
        query.order_by.assert_called_once_with("DESC:created_at", "DESC:id")

    def test_sort_by_none_uses_created_at_always_desc(self):
        query = MagicMock()
        query.order_by.return_value = query

        result = apply_sort(query, ModelWithCreatedAt, None, sort_desc=False)
        query.order_by.assert_called_once_with("DESC:created_at", "DESC:id")

    def test_sort_by_none_no_created_at_falls_back_to_tiebreaker(self):
        query = MagicMock()
        query.order_by.return_value = query

        result = apply_sort(query, ModelWithoutCreatedAt, None)
        query.order_by.assert_called_once_with("DESC:id")

    def test_sort_by_none_no_created_at_tiebreaker_asc(self):
        query = MagicMock()
        query.order_by.return_value = query

        result = apply_sort(query, ModelWithoutCreatedAt, None, sort_desc=False)
        query.order_by.assert_called_once_with("DESC:id")

    def test_sort_by_invalid_column_falls_back_to_tiebreaker(self):
        query = MagicMock()
        query.order_by.return_value = query

        result = apply_sort(query, ModelWithoutCreatedAt, "nonexistent", sort_desc=True)
        query.order_by.assert_called_once_with("DESC:id")

    def test_sort_by_invalid_column_asc(self):
        query = MagicMock()
        query.order_by.return_value = query

        result = apply_sort(query, ModelWithoutCreatedAt, "nonexistent", sort_desc=False)
        query.order_by.assert_called_once_with("ASC:id")

    def test_custom_tiebreaker(self):
        query = MagicMock()
        query.order_by.return_value = query

        result = apply_sort(query, ModelWithCreatedAt, "amount", tiebreaker="uuid")
        query.order_by.assert_called_once_with("DESC:amount", "DESC:uuid")
