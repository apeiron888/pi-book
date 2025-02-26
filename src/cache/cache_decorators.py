from functools import wraps
from typing import Callable, Any

from src.cache.cache_store import TTLCache


_DEFAULT_CACHE = TTLCache()


def cached(ttl: int = 300, tags: list[str] | None = None, key_builder: Callable[..., str] | None = None, cache: TTLCache | None = None):
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            c = cache or _DEFAULT_CACHE
            if key_builder:
                cache_key = key_builder(*args, **kwargs)
            else:
                cache_key = f"{func.__module__}:{func.__qualname__}:{args}:{sorted(kwargs.items())}"
            return c.get_or_set(cache_key, lambda: func(*args, **kwargs), ttl=ttl, tags=tags)
        return wrapper
    return decorator


def invalidate_cache(tags: list[str] | None = None, cache: TTLCache | None = None):
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            result = func(*args, **kwargs)
            c = cache or _DEFAULT_CACHE
            if tags:
                c.invalidate_tags(tags)
            return result
        return wrapper
    return decorator
