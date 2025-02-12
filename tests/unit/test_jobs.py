import pytest
from src.jobs.job_queue import InMemoryJobQueue, Priority
from src.jobs.job_runner import JobRunner
from src.jobs.job_status import JobStatus, validate_transition
from src.jobs.retry_policy import RetryPolicy
from src.jobs.dead_letter import DeadLetterStore
from src.jobs.scheduler import Scheduler


class TestJobQueue:
    def test_enqueue_creates_job(self):
        q = InMemoryJobQueue()
        job = q.enqueue("test", {"key": "val"})
        assert job.id is not None
        assert job.name == "test"
        assert job.status == "queued"
        assert job.payload == {"key": "val"}

    def test_dequeue_returns_job(self):
        q = InMemoryJobQueue()
        q.enqueue("test", {})
        job = q.dequeue()
        assert job is not None
        assert job.status == "running"

    def test_dequeue_empty(self):
        q = InMemoryJobQueue()
        assert q.dequeue() is None

    def test_priority_ordering(self):
        q = InMemoryJobQueue()
        q.enqueue("low", {}, priority=Priority.LOW)
        q.enqueue("high", {}, priority=Priority.HIGH)
        job = q.dequeue()
        assert job.name == "high"

    def test_complete_job(self):
        q = InMemoryJobQueue()
        job = q.enqueue("test", {})
        q.dequeue()
        q.complete(job.id)
        assert q.get(job.id).status == "completed"

    def test_fail_job(self):
        q = InMemoryJobQueue()
        job = q.enqueue("test", {})
        q.dequeue()
        q.fail(job.id, "something broke")
        assert q.get(job.id).status == "failed"
        assert q.get(job.id).error == "something broke"

    def test_cancel_queued_job(self):
        q = InMemoryJobQueue()
        job = q.enqueue("test", {})
        assert q.cancel(job.id) is True
        assert q.get(job.id).status == "cancelled"

    def test_list_by_status(self):
        q = InMemoryJobQueue()
        q.enqueue("a", {})
        q.enqueue("b", {})
        assert len(q.list_by_status("queued")) == 2

    def test_dependency_not_ready(self):
        q = InMemoryJobQueue()
        dep = q.enqueue("dep", {})
        q.enqueue("main", {}, depends_on=[dep.id])
        q.dequeue()  # dep comes out first
        assert q.dequeue() is None  # main blocked by dep not completed

    def test_dependency_ready(self):
        q = InMemoryJobQueue()
        dep = q.enqueue("dep", {})
        q.dequeue()  # dep comes out
        q.complete(dep.id)
        q.enqueue("main", {}, depends_on=[dep.id])
        main_job = q.dequeue()
        assert main_job is not None
        assert main_job.name == "main"


class TestJobStatus:
    def test_valid_transition(self):
        validate_transition(JobStatus.QUEUED, JobStatus.RUNNING)

    def test_invalid_transition(self):
        with pytest.raises(ValueError):
            validate_transition(JobStatus.COMPLETED, JobStatus.RUNNING)


class TestRetryPolicy:
    def test_backoff_increases(self):
        policy = RetryPolicy(base_delay_seconds=1.0, multiplier=2.0, jitter=False)
        assert policy.get_delay(1) == 1.0
        assert policy.get_delay(2) == 2.0
        assert policy.get_delay(3) == 4.0

    def test_max_delay_capped(self):
        policy = RetryPolicy(base_delay_seconds=1.0, multiplier=100.0, max_delay_seconds=10.0, jitter=False)
        assert policy.get_delay(3) <= 10.0

    def test_is_exhausted(self):
        policy = RetryPolicy(max_attempts=3)
        assert policy.is_exhausted(3) is True
        assert policy.is_exhausted(2) is False

    def test_should_retry_value_error(self):
        policy = RetryPolicy(max_attempts=3)
        assert policy.should_retry(1, ValueError("bad")) is False


class TestDeadLetter:
    def test_store_record(self):
        dl = DeadLetterStore()
        dl.store("job-1", "test", {"k": "v"}, "error msg", 3)
        assert dl.count() == 1
        assert dl.list_all()[0].job_name == "test"

    def test_clear(self):
        dl = DeadLetterStore()
        dl.store("job-1", "test", {}, "err", 1)
        dl.clear()
        assert dl.count() == 0
