import pytest
from unittest.mock import Mock, MagicMock, patch, ANY

from src.cache.cache_store import TTLCache
from src.cache.cache_decorators import cached, invalidate_cache


class TestCachedDecorator:
    def test_cached_defaults(self):
        cache = MagicMock(spec=TTLCache)
        cache.get_or_set.return_value = "computed"

        @cached(cache=cache)
        def my_func(x):
            return x * 2

        result = my_func(5)
        assert result == "computed"
        cache.get_or_set.assert_called_once_with(ANY, ANY, ttl=300, tags=None)

    def test_cached_custom_ttl(self):
        cache = MagicMock(spec=TTLCache)
        cache.get_or_set.return_value = "result"

        @cached(cache=cache, ttl=600)
        def my_func(x):
            return x

        my_func(10)
        cache.get_or_set.assert_called_once_with(ANY, ANY, ttl=600, tags=None)

    def test_cached_with_tags(self):
        cache = MagicMock(spec=TTLCache)
        cache.get_or_set.return_value = "result"

        @cached(cache=cache, tags=["tag1", "tag2"])
        def my_func():
            return "data"

        my_func()
        cache.get_or_set.assert_called_once_with(ANY, ANY, ttl=300, tags=["tag1", "tag2"])

    def test_cached_with_custom_key_builder(self):
        cache = MagicMock(spec=TTLCache)
        cache.get_or_set.return_value = "result"

        def key_builder(*args, **kwargs):
            return f"custom:{args[0]}:{kwargs.get('suffix', '')}"

        @cached(cache=cache, key_builder=key_builder)
        def my_func(x, suffix=""):
            return x

        my_func(42, suffix="hello")
        cache.get_or_set.assert_called_once_with("custom:42:hello", ANY, ttl=300, tags=None)

    def test_cached_hit_returns_cached_value(self):
        cache = MagicMock(spec=TTLCache)

        factory_calls = []

        @cached(cache=cache)
        def compute(n):
            factory_calls.append(n)
            return n * 2

        cache.get_or_set.side_effect = lambda key, factory, ttl=300, tags=None: factory()

        result1 = compute(5)
        assert result1 == 10
        assert len(factory_calls) == 1

        cache.get_or_set.side_effect = lambda key, factory, ttl=300, tags=None: "cached"

        result2 = compute(5)
        assert result2 == "cached"
        assert len(factory_calls) == 1

    def test_cached_miss_runs_factory(self):
        cache = MagicMock(spec=TTLCache)
        cache.get_or_set.side_effect = lambda key, factory, ttl=300, tags=None: factory()

        call_count = 0

        @cached(cache=cache)
        def compute():
            nonlocal call_count
            call_count += 1
            return "fresh"

        result = compute()
        assert result == "fresh"
        assert call_count == 1

    def test_cached_with_no_args(self):
        cache = MagicMock(spec=TTLCache)
        cache.get_or_set.return_value = "done"

        @cached(cache=cache)
        def simple():
            return "done"

        assert simple() == "done"
        cache.get_or_set.assert_called_once()

    def test_cached_default_cache(self):
        with patch("src.cache.cache_decorators._DEFAULT_CACHE") as mock_default:
            mock_default.get_or_set.return_value = "val"

            @cached()
            def f():
                return "val"

            assert f() == "val"
            mock_default.get_or_set.assert_called_once_with(ANY, ANY, ttl=300, tags=None)


class TestInvalidateCacheDecorator:
    def test_invalidate_with_tags(self):
        cache = MagicMock(spec=TTLCache)
        cache.invalidate_tags.return_value = 2

        @invalidate_cache(tags=["tag1", "tag2"], cache=cache)
        def update_data(x):
            return f"updated-{x}"

        result = update_data(5)
        assert result == "updated-5"
        cache.invalidate_tags.assert_called_once_with(["tag1", "tag2"])

    def test_invalidate_without_tags(self):
        cache = MagicMock(spec=TTLCache)

        @invalidate_cache(cache=cache)
        def update_data(x):
            return f"updated-{x}"

        result = update_data(5)
        assert result == "updated-5"
        cache.invalidate_tags.assert_not_called()

    def test_invalidate_no_matching_entries(self):
        cache = MagicMock(spec=TTLCache)
        cache.invalidate_tags.return_value = 0

        @invalidate_cache(tags=["nonexistent"], cache=cache)
        def do_nothing():
            return "ok"

        result = do_nothing()
        assert result == "ok"
        cache.invalidate_tags.assert_called_once_with(["nonexistent"])

    def test_invalidate_custom_cache(self):
        cache = MagicMock(spec=TTLCache)
        cache.invalidate_tags.return_value = 1

        @invalidate_cache(tags=["my_tag"], cache=cache)
        def my_func():
            return "data"

        assert my_func() == "data"
        cache.invalidate_tags.assert_called_once_with(["my_tag"])

    def test_invalidate_default_cache(self):
        with patch("src.cache.cache_decorators._DEFAULT_CACHE") as mock_default:
            mock_default.invalidate_tags.return_value = 1

            @invalidate_cache(tags=["tag1"])
            def f():
                return "ok"

            assert f() == "ok"
            mock_default.invalidate_tags.assert_called_once_with(["tag1"])

    def test_invalidate_empty_tags_list(self):
        cache = MagicMock(spec=TTLCache)

        @invalidate_cache(tags=[], cache=cache)
        def f():
            return "ok"

        assert f() == "ok"
        cache.invalidate_tags.assert_not_called()
