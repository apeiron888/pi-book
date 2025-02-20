from sqlalchemy.orm import Query
from sqlalchemy import or_


def apply_text_search(query: Query, model: type, search_text: str, fields: list[str]) -> Query:
    if not search_text or not fields:
        return query

    terms = search_text.strip().split()
    for term in terms:
        filters = []
        for field_name in fields:
            column = getattr(model, field_name, None)
            if column is not None:
                filters.append(column.ilike(f"%{term}%"))
        if filters:
            query = query.filter(or_(*filters))

    return query
