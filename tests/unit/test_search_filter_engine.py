import pytest
from unittest.mock import MagicMock, Mock, patch

from src.search.query_parser import Filter
from src.search.filter_engine import apply_filters, _apply_filter, build_tenant_scoped_query


class InExpr:
    def __init__(self, value):
        self.value = value

    def __repr__(self):
        return f"InExpr({self.value})"

    def __eq__(self, other):
        if isinstance(other, InExpr):
            return self.value == other.value
        return NotImplemented

    def __invert__(self):
        return f"NIN:{self.value}"


class FakeColumn:
    def __eq__(self, other):
        return f"EQ:{other}"

    def __ne__(self, other):
        return f"NE:{other}"

    def __gt__(self, other):
        return f"GT:{other}"

    def __ge__(self, other):
        return f"GE:{other}"

    def __lt__(self, other):
        return f"LT:{other}"

    def __le__(self, other):
        return f"LE:{other}"

    def in_(self, other):
        return InExpr(other)

    def contains(self, other):
        return f"CONTAINS:{other}"

    def startswith(self, other):
        return f"STARTSWITH:{other}"


class ModelWithValid:
    valid = FakeColumn()


class TestApplyFilters:
    def test_empty_filters(self):
        query = MagicMock()
        model = MagicMock()
        result = apply_filters(query, model, [])
        assert result is query

    def test_none_column_skipped(self):
        query = MagicMock()
        query.filter.return_value = query

        filters = [
            Filter(field="nonexistent", operator="eq", value="x"),
            Filter(field="valid", operator="eq", value="y"),
        ]

        result = apply_filters(query, ModelWithValid, filters)
        query.filter.assert_called_once_with("EQ:y")


class TestApplyFilter:
    def test_eq(self):
        query = MagicMock()
        query.filter.return_value = query
        col = FakeColumn()
        result = _apply_filter(query, col, "eq", "val")
        query.filter.assert_called_once_with("EQ:val")
        assert result is query

    def test_neq(self):
        query = MagicMock()
        query.filter.return_value = query
        col = FakeColumn()
        result = _apply_filter(query, col, "neq", "val")
        query.filter.assert_called_once_with("NE:val")
        assert result is query

    def test_gt(self):
        query = MagicMock()
        query.filter.return_value = query
        col = FakeColumn()
        result = _apply_filter(query, col, "gt", 10)
        query.filter.assert_called_once_with("GT:10")

    def test_gte(self):
        query = MagicMock()
        query.filter.return_value = query
        col = FakeColumn()
        result = _apply_filter(query, col, "gte", 10)
        query.filter.assert_called_once_with("GE:10")

    def test_lt(self):
        query = MagicMock()
        query.filter.return_value = query
        col = FakeColumn()
        result = _apply_filter(query, col, "lt", 10)
        query.filter.assert_called_once_with("LT:10")

    def test_lte(self):
        query = MagicMock()
        query.filter.return_value = query
        col = FakeColumn()
        result = _apply_filter(query, col, "lte", 10)
        query.filter.assert_called_once_with("LE:10")

    def test_in_with_list(self):
        query = MagicMock()
        query.filter.return_value = query
        col = FakeColumn()
        result = _apply_filter(query, col, "in", ["a", "b"])
        query.filter.assert_called_once_with(InExpr(["a", "b"]))

    def test_in_with_non_list(self):
        query = MagicMock()
        query.filter.return_value = query
        col = FakeColumn()
        result = _apply_filter(query, col, "in", "single")
        query.filter.assert_called_once_with(InExpr(["single"]))

    def test_nin_with_list(self):
        query = MagicMock()
        query.filter.return_value = query
        col = FakeColumn()
        result = _apply_filter(query, col, "nin", ["a", "b"])
        query.filter.assert_called_once_with("NIN:['a', 'b']")

    def test_nin_with_non_list(self):
        query = MagicMock()
        query.filter.return_value = query
        col = FakeColumn()
        result = _apply_filter(query, col, "nin", "single")
        query.filter.assert_called_once_with("NIN:['single']")

    def test_contains(self):
        query = MagicMock()
        query.filter.return_value = query
        col = FakeColumn()
        result = _apply_filter(query, col, "contains", "pattern")
        query.filter.assert_called_once_with("CONTAINS:pattern")

    def test_startswith(self):
        query = MagicMock()
        query.filter.return_value = query
        col = FakeColumn()
        result = _apply_filter(query, col, "startswith", "prefix")
        query.filter.assert_called_once_with("STARTSWITH:prefix")

    def test_unsupported_operator_returns_query_unchanged(self):
        query = MagicMock()
        col = FakeColumn()
        result = _apply_filter(query, col, "unsupported", "val")
        assert result is query


class TestBuildTenantScopedQuery:
    def test_with_tenant_id_column(self):
        query = MagicMock()
        query.filter.return_value = query

        model = MagicMock()
        model.tenant_id = FakeColumn()

        with patch("src.search.filter_engine.inspect") as mock_inspect:
            mock_mapper = MagicMock()
            col_mock = MagicMock()
            col_mock.name = "tenant_id"
            mock_mapper.columns = [col_mock]
            mock_inspect.return_value = mock_mapper

            result = build_tenant_scoped_query(query, model, "tenant-1")

            query.filter.assert_called_once_with("EQ:tenant-1")
            assert result is query

    def test_without_tenant_id_column(self):
        query = MagicMock()

        model = MagicMock()

        with patch("src.search.filter_engine.inspect") as mock_inspect:
            mock_mapper = MagicMock()
            col_mock = MagicMock()
            col_mock.name = "other_field"
            mock_mapper.columns = [col_mock]
            mock_inspect.return_value = mock_mapper

            result = build_tenant_scoped_query(query, model, "tenant-1")
            assert result is query
            query.filter.assert_not_called()
