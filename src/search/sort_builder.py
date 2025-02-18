from sqlalchemy.orm import Query


def apply_sort(query: Query, model: type, sort_by: str | None, sort_desc: bool = True, tiebreaker: str = "id") -> Query:
    if sort_by:
        column = getattr(model, sort_by, None)
        if column is not None:
            if sort_desc:
                query = query.order_by(column.desc(), getattr(model, tiebreaker).desc())
            else:
                query = query.order_by(column.asc(), getattr(model, tiebreaker).asc())
        else:
            query = query.order_by(getattr(model, tiebreaker).desc() if sort_desc else getattr(model, tiebreaker).asc())
    else:
        default_col = getattr(model, "created_at", None)
        if default_col is not None:
            query = query.order_by(default_col.desc(), getattr(model, tiebreaker).desc())
        else:
            query = query.order_by(getattr(model, tiebreaker).desc())
    return query
