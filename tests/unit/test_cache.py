import pytest
import time
from src.cache.cache_store import TTLCache
from src.cache.cache_decorators import cached, invalidate_cache
from src.cache.cache_stats import CacheStats
from src.cache.cache_warmer import CacheWarmer


class TestTTLCache:
    def test_set_and_get(self):
        c = TTLCache()
        c.set("key1", "value1")
        assert c.get("key1") == "value1"

    def test_get_missing(self):
        c = TTLCache()
        assert c.get("missing") is None

    def test_ttl_expiry(self):
        c = TTLCache(default_ttl=1)
        c.set("key", "val")
        assert c.get("key") == "val"
        time.sleep(1.1)
        assert c.get("key") is None

    def test_delete(self):
        c = TTLCache()
        c.set("key", "val")
        assert c.delete("key") is True
        assert c.get("key") is None

    def test_tag_invalidation(self):
        c = TTLCache()
        c.set("k1", "v1", tags=["tag1"])
        c.set("k2", "v2", tags=["tag1"])
        c.set("k3", "v3", tags=["tag2"])
        assert c.invalidate_tag("tag1") == 2
        assert c.get("k1") is None
        assert c.get("k2") is None
        assert c.get("k3") == "v3"

    def test_invalidate_tags(self):
        c = TTLCache()
        c.set("k1", "v1", tags=["a", "b"])
        c.set("k2", "v2", tags=["b"])
        assert c.invalidate_tags(["a", "b"]) == 2

    def test_get_or_set_with_factory(self):
        c = TTLCache()
        factory_calls = []
        def factory():
            factory_calls.append(1)
            return "computed"

        result1 = c.get_or_set("key", factory)
        assert result1 == "computed"
        assert len(factory_calls) == 1

        result2 = c.get_or_set("key", factory)
        assert result2 == "computed"
        assert len(factory_calls) == 1

    def test_clear(self):
        c = TTLCache()
        c.set("a", 1)
        c.set("b", 2)
        c.clear()
        assert c.size == 0

    def test_size(self):
        c = TTLCache()
        assert c.size == 0
        c.set("a", 1)
        assert c.size == 1


class TestCacheStats:
    def test_hit_rate(self):
        stats = CacheStats()
        assert stats.hit_rate == 0.0
        stats.record_hit()
        stats.record_hit()
        stats.record_miss()
        assert stats.hit_rate == pytest.approx(2 / 3)

    def test_to_dict(self):
        stats = CacheStats()
        stats.record_hit()
        d = stats.to_dict()
        assert d["hits"] == 1
        assert d["hit_rate"] > 0

    def test_reset(self):
        stats = CacheStats()
        stats.record_hit()
        stats.reset()
        assert stats.hits == 0


class TestCacheWarmer:
    def test_warm_all(self):
        cache = TTLCache()
        warmer = CacheWarmer(cache)
        calls = []
        warmer.register("k1", lambda: calls.append(1) or "v1")
        count = warmer.warm_all()
        assert count == 1
        assert cache.get("k1") == "v1"
