import pytest
from src.search.pagination import CursorEncoder, CURSOR, build_page
from src.search.query_parser import parse_query_params, Filter
from src.search.sort_builder import apply_sort
from unittest.mock import Mock


class TestCursorPagination:
    def test_encode_decode(self):
        cursor = CURSOR.encode("2025-01-15", "abc-123")
        sort_val, tiebreaker = CURSOR.decode(cursor)
        assert sort_val == "2025-01-15"
        assert tiebreaker == "abc-123"

    def test_invalid_cursor_raises(self):
        with pytest.raises(ValueError):
            CURSOR.decode("not-a-valid-cursor")

    def test_build_page_with_more(self):
        items = [Mock(id=f"item-{i}", created_at=f"2025-01-{i+1:02d}") for i in range(10)]
        page = build_page(items, 5, sort_key="created_at")
        assert len(page.items) < 10
        assert page.has_more is True
        assert page.next_cursor is not None

    def test_build_page_no_more(self):
        items = [Mock(id=f"item-{i}") for i in range(3)]
        page = build_page(items, 10, sort_key="id")
        assert len(page.items) == 3
        assert page.has_more is False
        assert page.next_cursor is None


class TestQueryParser:
    def test_parse_filter_eq(self):
        params = {"filter[status__eq]": "active", "filter[type]": "asset"}
        filters = parse_query_params(params).filters
        assert len(filters) == 2
        eq_filters = [f for f in filters if f.operator == "eq"]
        assert len(eq_filters) >= 1

    def test_parse_search(self):
        spec = parse_query_params({"q": "search text"})
        assert spec.search_text == "search text"

    def test_parse_limit(self):
        spec = parse_query_params({"limit": "20"})
        assert spec.limit == 20

    def test_parse_limit_capped(self):
        spec = parse_query_params({"limit": "500"})
        assert spec.limit <= 200

    def test_parse_sort(self):
        spec = parse_query_params({"sort": "amount", "order": "asc"})
        assert spec.sort_by == "amount"
        assert spec.sort_desc is False
