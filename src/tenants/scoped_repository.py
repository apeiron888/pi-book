from sqlalchemy.orm import Query

from src.tenants.context import get_current_tenant_id


class ScopedRepository:
    def __init__(self, model_class: type):
        self._model = model_class

    def _apply_tenant_scope(self, query: Query) -> Query:
        tenant_id = get_current_tenant_id()
        if tenant_id is not None and hasattr(self._model, "tenant_id"):
            import uuid
            try:
                tid = uuid.UUID(tenant_id) if isinstance(tenant_id, str) else tenant_id
                return query.filter(self._model.tenant_id == tid)
            except (ValueError, AttributeError):
                return query.filter(self._model.tenant_id == tenant_id)
        return query

    def find_by_id(self, db, entity_id, tenant_scoped: bool = True):
        query = db.query(self._model).filter(self._model.id == entity_id)
        if tenant_scoped:
            query = self._apply_tenant_scope(query)
        return query.first()

    def find_all(self, db, tenant_scoped: bool = True):
        query = db.query(self._model)
        if tenant_scoped:
            query = self._apply_tenant_scope(query)
        return query.all()

    def find_by(self, db, **kwargs):
        query = db.query(self._model).filter_by(**kwargs)
        query = self._apply_tenant_scope(query)
        return query.all()

    def count(self, db, tenant_scoped: bool = True):
        query = db.query(self._model)
        if tenant_scoped:
            query = self._apply_tenant_scope(query)
        return query.count()
