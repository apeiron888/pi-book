import pytest
from unittest.mock import MagicMock, Mock, call, patch

from src.search.text_search import apply_text_search


class TestApplyTextSearch:
    def test_empty_search_text(self):
        query = MagicMock()
        model = MagicMock()
        result = apply_text_search(query, model, "", ["name"])
        assert result is query

    def test_none_search_text(self):
        query = MagicMock()
        model = MagicMock()
        result = apply_text_search(query, model, None, ["name"])
        assert result is query

    def test_empty_fields(self):
        query = MagicMock()
        model = MagicMock()
        result = apply_text_search(query, model, "search", [])
        assert result is query

    @patch("src.search.text_search.or_")
    def test_single_term_single_field(self, mock_or):
        mock_or.side_effect = lambda *args: args

        query = MagicMock()
        query.filter.return_value = query

        model = MagicMock()
        model.name = MagicMock()
        model.name.ilike.return_value = MagicMock()

        result = apply_text_search(query, model, "hello", ["name"])
        assert result is query
        query.filter.assert_called_once()

    @patch("src.search.text_search.or_")
    def test_single_term_multiple_fields(self, mock_or):
        mock_or.side_effect = lambda *args: args

        query = MagicMock()
        query.filter.return_value = query

        model = MagicMock()
        model.name = MagicMock()
        model.name.ilike.return_value = MagicMock()
        model.email = MagicMock()
        model.email.ilike.return_value = MagicMock()

        result = apply_text_search(query, model, "hello", ["name", "email"])
        assert result is query
        query.filter.assert_called_once()
        assert mock_or.call_count == 1

    @patch("src.search.text_search.or_")
    def test_multiple_terms_single_field(self, mock_or):
        mock_or.side_effect = lambda *args: args

        query = MagicMock()
        query.filter.return_value = query

        model = MagicMock()
        model.name = MagicMock()
        model.name.ilike.return_value = MagicMock()

        apply_text_search(query, model, "hello world", ["name"])
        assert query.filter.call_count == 2
        assert mock_or.call_count == 2

    @patch("src.search.text_search.or_")
    def test_multiple_terms_multiple_fields(self, mock_or):
        mock_or.side_effect = lambda *args: args

        query = MagicMock()
        query.filter.return_value = query

        model = MagicMock()
        model.name = MagicMock()
        model.name.ilike.return_value = MagicMock()
        model.email = MagicMock()
        model.email.ilike.return_value = MagicMock()

        apply_text_search(query, model, "john doe", ["name", "email"])
        assert query.filter.call_count == 2
        assert mock_or.call_count == 2

    def test_none_column_skipped(self):
        query = MagicMock()
        query.filter.return_value = query

        model = MagicMock()
        del model.name

        apply_text_search(query, model, "hello", ["name"])
        query.filter.assert_not_called()

    @patch("src.search.text_search.or_")
    def test_terms_are_stripped(self, mock_or):
        mock_or.side_effect = lambda *args: args

        query = MagicMock()
        query.filter.return_value = query

        model = MagicMock()
        model.name = MagicMock()
        model.name.ilike.return_value = MagicMock()

        apply_text_search(query, model, "  spaced  ", ["name"])
        query.filter.assert_called_once()
        assert mock_or.call_count == 1

    def test_no_filters_when_all_columns_none(self):
        query = MagicMock()
        query.filter.return_value = query

        model = MagicMock()
        del model.f1
        del model.f2

        apply_text_search(query, model, "hello world", ["f1", "f2"])
        query.filter.assert_not_called()
