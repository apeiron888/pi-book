from dataclasses import dataclass, field
from typing import Any


@dataclass
class Filter:
    field: str
    operator: str
    value: Any


@dataclass
class QuerySpec:
    filters: list[Filter] = field(default_factory=list)
    search_text: str | None = None
    sort_by: str | None = None
    sort_desc: bool = True
    limit: int = 50
    cursor: str | None = None


SUPPORTED_OPERATORS = {"eq", "neq", "gt", "gte", "lt", "lte", "in", "nin", "contains", "startswith"}


def parse_filter_params(params: dict) -> list[Filter]:
    filters = []
    for key, value in params.items():
        if key.startswith("filter["):
            inner = key[7:-1]
            if "__" in inner:
                field_name, operator = inner.rsplit("__", 1)
                if operator not in SUPPORTED_OPERATORS:
                    continue
            else:
                field_name = inner
                operator = "eq"
            filters.append(Filter(field=field_name, operator=operator, value=value))
    return filters


def parse_query_params(params: dict) -> QuerySpec:
    filters = parse_filter_params(params)
    spec = QuerySpec(filters=filters)

    if "q" in params:
        spec.search_text = params["q"]
    if "sort" in params:
        spec.sort_by = params["sort"]
    if "order" in params:
        spec.sort_desc = params["order"].lower() == "desc"
    if "limit" in params:
        try:
            spec.limit = min(int(params["limit"]), 200)
        except (ValueError, TypeError):
            pass
    if "cursor" in params:
        spec.cursor = params["cursor"]

    return spec


def filters_to_dict(filters: list[Filter]) -> dict:
    result = {}
    for f in filters:
        if f.operator == "eq":
            result[f.field] = f.value
        else:
            result[f"{f.field}__{f.operator}"] = f.value
    return result
