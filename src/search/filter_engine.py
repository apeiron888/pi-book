from typing import Any
from sqlalchemy.orm import Query
from sqlalchemy import inspect

from src.search.query_parser import Filter


def apply_filters(query: Query, model: type, filters: list[Filter]) -> Query:
    for f in filters:
        column = getattr(model, f.field, None)
        if column is None:
            continue
        query = _apply_filter(query, column, f.operator, f.value)
    return query


def _apply_filter(query: Query, column: Any, operator: str, value: Any) -> Query:
    if operator == "eq":
        return query.filter(column == value)
    elif operator == "neq":
        return query.filter(column != value)
    elif operator == "gt":
        return query.filter(column > value)
    elif operator == "gte":
        return query.filter(column >= value)
    elif operator == "lt":
        return query.filter(column < value)
    elif operator == "lte":
        return query.filter(column <= value)
    elif operator == "in":
        if not isinstance(value, list):
            value = [value]
        return query.filter(column.in_(value))
    elif operator == "nin":
        if not isinstance(value, list):
            value = [value]
        return query.filter(~column.in_(value))
    elif operator == "contains":
        return query.filter(column.contains(value))
    elif operator == "startswith":
        return query.filter(column.startswith(value))
    return query


def build_tenant_scoped_query(query: Query, model: type, tenant_id: Any) -> Query:
    mapper = inspect(model)
    if "tenant_id" in [c.name for c in mapper.columns]:
        return query.filter(model.tenant_id == tenant_id)
    return query
