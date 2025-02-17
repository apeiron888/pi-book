import base64
import json
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

T = TypeVar("T")


@dataclass
class CursorPage(Generic[T]):
    items: list[T]
    next_cursor: str | None
    has_more: bool
    total: int | None = None


class CursorEncoder:
    def encode(self, sort_value: Any, tiebreaker: Any) -> str:
        payload = json.dumps(
            {"s": str(sort_value), "t": str(tiebreaker)},
            sort_keys=True,
            default=str,
        )
        return base64.urlsafe_b64encode(payload.encode()).decode()

    def decode(self, cursor: str) -> tuple[Any, Any]:
        try:
            payload = base64.urlsafe_b64decode(cursor.encode()).decode()
            data = json.loads(payload)
            return data["s"], data["t"]
        except (json.JSONDecodeError, KeyError, ValueError):
            raise ValueError("Invalid cursor format")

    def encode_offset(self, offset: int) -> str:
        payload = json.dumps({"offset": offset})
        return base64.urlsafe_b64encode(payload.encode()).decode()

    def decode_offset(self, cursor: str) -> int:
        try:
            payload = base64.urlsafe_b64decode(cursor.encode()).decode()
            data = json.loads(payload)
            return data["offset"]
        except (json.JSONDecodeError, KeyError, ValueError):
            raise ValueError("Invalid cursor format")


CURSOR = CursorEncoder()


@dataclass
class PageParams:
    limit: int = 50
    cursor: str | None = None
    offset: int | None = None


def build_page(items: list[T], limit: int, sort_key: str = "id", has_more: bool | None = None) -> CursorPage[T]:
    if has_more is None:
        has_more = len(items) > limit
        items = items[:limit]

    next_cursor = None
    if has_more and items:
        last = items[-1]
        last_id = getattr(last, "id", str(last))
        sort_value = getattr(last, sort_key, last_id)
        next_cursor = CURSOR.encode(sort_value, last_id)

    return CursorPage(
        items=items,
        next_cursor=next_cursor,
        has_more=has_more,
    )
