from datetime import datetime, date
import pytest
from unittest.mock import Mock, MagicMock, patch, ANY

from src.audit.audit_repository import AuditRepository
from src.audit.models import AuditLog


class MockColumn:
    def __eq__(self, other):
        return MagicMock()

    def __ge__(self, other):
        return MagicMock()

    def __le__(self, other):
        return MagicMock()

    def desc(self):
        return MagicMock()


@pytest.fixture(autouse=True)
def patch_audit_columns():
    with patch.object(AuditLog, "actor_id", MagicMock(), create=True):
        with patch.object(AuditLog, "resource_type", MagicMock(), create=True):
            with patch.object(AuditLog, "created_at", MockColumn(), create=True):
                yield


class TestAuditRepository:
    def _make_query_mock(self):
        q = MagicMock()
        q.filter.return_value = q
        q.order_by.return_value = q
        q.offset.return_value = q
        q.limit.return_value = q
        q.all.return_value = []
        q.count.return_value = 0
        return q

    def test_init(self):
        db = Mock()
        repo = AuditRepository(db)
        assert repo.db is db

    def test_query_no_filters(self):
        db = Mock()
        q = self._make_query_mock()
        db.query.return_value = q

        repo = AuditRepository(db)
        result = repo.query()

        db.query.assert_called_once_with(AuditLog)
        q.order_by.assert_called_once()
        q.offset.assert_called_once_with(0)
        q.limit.assert_called_once_with(100)
        q.all.assert_called_once()
        assert result == []

    def test_query_with_tenant_id(self):
        db = Mock()
        q = self._make_query_mock()
        db.query.return_value = q

        repo = AuditRepository(db)
        repo.query(tenant_id="t1")

        assert q.filter.call_count == 1

    def test_query_with_actor_id(self):
        db = Mock()
        q = self._make_query_mock()
        db.query.return_value = q

        repo = AuditRepository(db)
        repo.query(actor_id="u1")

        assert q.filter.call_count == 1

    def test_query_with_resource_type(self):
        db = Mock()
        q = self._make_query_mock()
        db.query.return_value = q

        repo = AuditRepository(db)
        repo.query(resource_type="transaction")

        assert q.filter.call_count == 1

    def test_query_with_action(self):
        db = Mock()
        q = self._make_query_mock()
        db.query.return_value = q

        repo = AuditRepository(db)
        repo.query(action="create")

        assert q.filter.call_count == 1

    def test_query_with_start_date(self):
        db = Mock()
        q = self._make_query_mock()
        db.query.return_value = q

        repo = AuditRepository(db)
        repo.query(start_date=date(2025, 1, 1))

        assert q.filter.call_count == 1

    def test_query_with_end_date(self):
        db = Mock()
        q = self._make_query_mock()
        db.query.return_value = q

        repo = AuditRepository(db)
        repo.query(end_date=date(2025, 12, 31))

        assert q.filter.call_count == 1

    def test_query_with_all_filters(self):
        db = Mock()
        q = self._make_query_mock()
        db.query.return_value = q

        repo = AuditRepository(db)
        repo.query(
            tenant_id="t1",
            actor_id="u1",
            resource_type="report",
            action="export",
            start_date=date(2025, 1, 1),
            end_date=date(2025, 6, 30),
            limit=50,
            offset=10,
        )

        assert q.filter.call_count == 6
        q.offset.assert_called_once_with(10)
        q.limit.assert_called_once_with(50)

    def test_query_empty_results(self):
        db = Mock()
        q = self._make_query_mock()
        q.all.return_value = []
        db.query.return_value = q

        repo = AuditRepository(db)
        result = repo.query()

        assert result == []

    def test_query_custom_limit_and_offset(self):
        db = Mock()
        q = self._make_query_mock()
        db.query.return_value = q

        repo = AuditRepository(db)
        repo.query(limit=10, offset=5)

        q.offset.assert_called_once_with(5)
        q.limit.assert_called_once_with(10)

    def test_count_no_filters(self):
        db = Mock()
        q = self._make_query_mock()
        q.count.return_value = 42
        db.query.return_value = q

        repo = AuditRepository(db)
        result = repo.count()

        assert result == 42
        db.query.assert_called_once_with(AuditLog)

    def test_count_with_tenant_id(self):
        db = Mock()
        q = self._make_query_mock()
        q.count.return_value = 7
        db.query.return_value = q

        repo = AuditRepository(db)
        result = repo.count(tenant_id="t1")

        assert result == 7
        assert q.filter.call_count == 1

    def test_count_with_actor_id(self):
        db = Mock()
        q = self._make_query_mock()
        q.count.return_value = 5
        db.query.return_value = q

        repo = AuditRepository(db)
        repo.count(actor_id="u1")

        assert q.filter.call_count == 1

    def test_count_with_resource_type(self):
        db = Mock()
        q = self._make_query_mock()
        q.count.return_value = 3
        db.query.return_value = q

        repo = AuditRepository(db)
        repo.count(resource_type="account")

        assert q.filter.call_count == 1

    def test_count_with_action(self):
        db = Mock()
        q = self._make_query_mock()
        q.count.return_value = 2
        db.query.return_value = q

        repo = AuditRepository(db)
        repo.count(action="update")

        assert q.filter.call_count == 1

    def test_count_with_start_date(self):
        db = Mock()
        q = self._make_query_mock()
        q.count.return_value = 3
        db.query.return_value = q

        repo = AuditRepository(db)
        result = repo.count(start_date=date(2025, 1, 1))

        assert result == 3
        assert q.filter.call_count == 1

    def test_count_with_end_date(self):
        db = Mock()
        q = self._make_query_mock()
        q.count.return_value = 3
        db.query.return_value = q

        repo = AuditRepository(db)
        result = repo.count(end_date=date(2025, 12, 31))

        assert result == 3
        assert q.filter.call_count == 1

    def test_count_zero_results(self):
        db = Mock()
        q = self._make_query_mock()
        q.count.return_value = 0
        db.query.return_value = q

        repo = AuditRepository(db)
        result = repo.count()

        assert result == 0

    def test_count_with_all_filters(self):
        db = Mock()
        q = self._make_query_mock()
        q.count.return_value = 1
        db.query.return_value = q

        repo = AuditRepository(db)
        result = repo.count(
            tenant_id="t1",
            actor_id="u1",
            resource_type="invoice",
            action="create",
            start_date=date(2025, 1, 1),
            end_date=date(2025, 12, 31),
        )

        assert result == 1
        assert q.filter.call_count == 6
