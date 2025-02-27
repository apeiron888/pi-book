from dataclasses import dataclass, field
import time


@dataclass
class CacheStats:
    hits: int = 0
    misses: int = 0
    sets: int = 0
    evictions: int = 0
    tag_invalidations: int = 0
    _start_time: float = field(default_factory=time.time)

    def record_hit(self) -> None:
        self.hits += 1

    def record_miss(self) -> None:
        self.misses += 1

    def record_set(self) -> None:
        self.sets += 1

    def record_eviction(self) -> None:
        self.evictions += 1

    def record_tag_invalidation(self) -> None:
        self.tag_invalidations += 1

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        if total == 0:
            return 0.0
        return self.hits / total

    @property
    def uptime_seconds(self) -> float:
        return time.time() - self._start_time

    def to_dict(self) -> dict:
        return {
            "hits": self.hits,
            "misses": self.misses,
            "sets": self.sets,
            "evictions": self.evictions,
            "tag_invalidations": self.tag_invalidations,
            "hit_rate": round(self.hit_rate, 4),
            "uptime_seconds": round(self.uptime_seconds, 2),
        }

    def reset(self) -> None:
        self.hits = 0
        self.misses = 0
        self.sets = 0
        self.evictions = 0
        self.tag_invalidations = 0
        self._start_time = time.time()
