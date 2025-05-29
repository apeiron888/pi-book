import uuid
import pytest
from unittest.mock import Mock, MagicMock, patch

from src.tenants.scoped_repository import ScopedRepository


class ModelWithTenant:
    id = "id-col"
    tenant_id = MagicMock(name="tenant_id")
    name = "name-col"


class ModelWithoutTenant:
    id = "id-col"
    name = "name-col"


class TestScopedRepository:
    def test_init(self):
        repo = ScopedRepository(ModelWithTenant)
        assert repo._model is ModelWithTenant

    def test_apply_tenant_scope_no_tenant_context(self):
        repo = ScopedRepository(ModelWithTenant)
        query = MagicMock()

        with patch("src.tenants.scoped_repository.get_current_tenant_id", return_value=None):
            result = repo._apply_tenant_scope(query)

        assert result is query
        query.filter.assert_not_called()

    def test_apply_tenant_scope_model_without_tenant_id(self):
        repo = ScopedRepository(ModelWithoutTenant)
        query = MagicMock()

        with patch("src.tenants.scoped_repository.get_current_tenant_id", return_value="tenant-1"):
            result = repo._apply_tenant_scope(query)

        assert result is query
        query.filter.assert_not_called()

    def test_apply_tenant_scope_valid_uuid_string(self):
        repo = ScopedRepository(ModelWithTenant)
        query = MagicMock()
        query.filter.return_value = query

        valid_uuid = "550e8400-e29b-41d4-a716-446655440000"

        with patch("src.tenants.scoped_repository.get_current_tenant_id", return_value=valid_uuid):
            result = repo._apply_tenant_scope(query)

        query.filter.assert_called_once()
        assert result is query

    def test_apply_tenant_scope_non_uuid_string(self):
        repo = ScopedRepository(ModelWithTenant)
        query = MagicMock()
        query.filter.return_value = query

        with patch("src.tenants.scoped_repository.get_current_tenant_id", return_value="not-a-uuid"):
            result = repo._apply_tenant_scope(query)

        query.filter.assert_called_once()
        assert result is query

    def test_find_by_id_with_tenant_scope(self):
        db = MagicMock()
        query = MagicMock()
        query.filter.return_value = query
        query.first.return_value = "entity-1"
        db.query.return_value = query

        repo = ScopedRepository(ModelWithTenant)

        with patch("src.tenants.scoped_repository.get_current_tenant_id", return_value="tenant-1"):
            result = repo.find_by_id(db, "entity-id")

        assert result == "entity-1"
        db.query.assert_called_once_with(ModelWithTenant)
        query.filter.assert_any_call(ModelWithTenant.id == "entity-id")

    def test_find_by_id_without_tenant_scope(self):
        db = MagicMock()
        query = MagicMock()
        query.filter.return_value = query
        query.first.return_value = "entity-1"
        db.query.return_value = query

        repo = ScopedRepository(ModelWithTenant)

        with patch("src.tenants.scoped_repository.get_current_tenant_id", return_value="tenant-1"):
            result = repo.find_by_id(db, "entity-id", tenant_scoped=False)

        assert result == "entity-1"
        db.query.assert_called_once_with(ModelWithTenant)

    def test_find_by_id_not_found(self):
        db = MagicMock()
        query = MagicMock()
        query.filter.return_value = query
        query.first.return_value = None
        db.query.return_value = query

        repo = ScopedRepository(ModelWithTenant)

        with patch("src.tenants.scoped_repository.get_current_tenant_id", return_value=None):
            result = repo.find_by_id(db, "nonexistent")

        assert result is None

    def test_find_all_with_tenant_scope(self):
        db = MagicMock()
        query = MagicMock()
        query.filter.return_value = query
        query.all.return_value = ["e1", "e2"]
        db.query.return_value = query

        repo = ScopedRepository(ModelWithTenant)

        with patch("src.tenants.scoped_repository.get_current_tenant_id", return_value="tenant-1"):
            result = repo.find_all(db)

        assert result == ["e1", "e2"]

    def test_find_all_without_tenant_scope(self):
        db = MagicMock()
        query = MagicMock()
        query.all.return_value = ["e1", "e2"]
        db.query.return_value = query

        repo = ScopedRepository(ModelWithTenant)

        with patch("src.tenants.scoped_repository.get_current_tenant_id", return_value="tenant-1"):
            result = repo.find_all(db, tenant_scoped=False)

        assert result == ["e1", "e2"]
        query.filter.assert_not_called()

    def test_find_by(self):
        db = MagicMock()
        query = MagicMock()
        query.filter_by.return_value = query
        query.filter.return_value = query
        query.all.return_value = ["e1"]
        db.query.return_value = query

        repo = ScopedRepository(ModelWithTenant)

        with patch("src.tenants.scoped_repository.get_current_tenant_id", return_value="tenant-1"):
            result = repo.find_by(db, name="test")

        assert result == ["e1"]
        query.filter_by.assert_called_once_with(name="test")

    def test_find_by_no_tenant(self):
        db = MagicMock()
        query = MagicMock()
        query.filter_by.return_value = query
        query.all.return_value = []
        db.query.return_value = query

        repo = ScopedRepository(ModelWithTenant)

        with patch("src.tenants.scoped_repository.get_current_tenant_id", return_value=None):
            result = repo.find_by(db, name="test")

        assert result == []

    def test_count_with_tenant_scope(self):
        db = MagicMock()
        query = MagicMock()
        query.filter.return_value = query
        query.count.return_value = 5
        db.query.return_value = query

        repo = ScopedRepository(ModelWithTenant)

        with patch("src.tenants.scoped_repository.get_current_tenant_id", return_value="tenant-1"):
            result = repo.count(db)

        assert result == 5

    def test_count_without_tenant_scope(self):
        db = MagicMock()
        query = MagicMock()
        query.count.return_value = 10
        db.query.return_value = query

        repo = ScopedRepository(ModelWithTenant)

        with patch("src.tenants.scoped_repository.get_current_tenant_id", return_value="tenant-1"):
            result = repo.count(db, tenant_scoped=False)

        assert result == 10
        query.filter.assert_not_called()

    def test_count_no_tenant_context(self):
        db = MagicMock()
        query = MagicMock()
        query.count.return_value = 3
        db.query.return_value = query

        repo = ScopedRepository(ModelWithTenant)

        with patch("src.tenants.scoped_repository.get_current_tenant_id", return_value=None):
            result = repo.count(db)

        assert result == 3
