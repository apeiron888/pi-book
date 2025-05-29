from itertools import chain, repeat
import pytest
from unittest.mock import Mock, MagicMock, patch, call

from src.jobs.job_runner import JobRunner
from src.jobs.job_queue import Job
from src.jobs.retry_policy import RetryPolicy
from src.jobs.dead_letter import DeadLetterStore


class TestJobRunner:
    def test_init_default_dead_letter(self):
        queue = Mock()
        runner = JobRunner(queue)
        assert runner._queue is queue
        assert isinstance(runner._dead_letter, DeadLetterStore)

    def test_init_custom_dead_letter(self):
        queue = Mock()
        dead_letter = Mock(spec=DeadLetterStore)
        runner = JobRunner(queue, dead_letter)
        assert runner._dead_letter is dead_letter

    def test_register_handler(self):
        queue = Mock()
        runner = JobRunner(queue)
        handler = Mock()
        runner.register_handler("test_type", handler)
        assert runner._handlers["test_type"] is handler

    def test_set_retry_policy(self):
        queue = Mock()
        runner = JobRunner(queue)
        policy = RetryPolicy(max_attempts=5)
        runner.set_retry_policy(policy)
        assert runner._retry_policy is policy

    def test_start_stop(self):
        queue = Mock()
        runner = JobRunner(queue)
        runner.start(interval=0.01)
        assert runner._running is True
        assert runner._thread is not None
        assert runner._thread.daemon is True
        runner.stop()
        assert runner._running is False

    def test_stop_without_start(self):
        queue = Mock()
        runner = JobRunner(queue)
        runner.stop()
        assert runner._running is False

    def test_process_next_no_job(self):
        queue = Mock()
        queue.dequeue.return_value = None
        runner = JobRunner(queue)
        runner._process_next()
        queue.dequeue.assert_called_once()

    def test_process_next_no_handler(self):
        queue = Mock()
        job = MagicMock(spec=Job)
        job.id = "job-1"
        job.name = "unknown_type"
        queue.dequeue.return_value = job

        runner = JobRunner(queue)
        runner._process_next()

        queue.fail.assert_called_once_with(
            "job-1", "No handler registered for job type: unknown_type"
        )

    def test_process_next_handler_success(self):
        queue = Mock()
        job = MagicMock(spec=Job)
        job.id = "job-1"
        job.name = "my_job"
        queue.dequeue.return_value = job

        handler = Mock()
        runner = JobRunner(queue)
        runner.register_handler("my_job", handler)
        runner._process_next()

        handler.assert_called_once_with(job)
        queue.complete.assert_called_once_with("job-1")

    def test_process_next_handler_retry_and_re_enqueue(self):
        queue = Mock()
        job = MagicMock(spec=Job)
        job.id = "job-1"
        job.name = "my_job"
        job.attempt = 1
        job.payload = {"key": "val"}
        job.depends_on = ["dep-1"]
        job.max_attempts = 3
        queue.dequeue.return_value = job

        handler = Mock(side_effect=RuntimeError("transient error"))

        policy = Mock(spec=RetryPolicy)
        policy.should_retry.return_value = True
        policy.get_delay.return_value = 0.01

        runner = JobRunner(queue)
        runner.register_handler("my_job", handler)
        runner.set_retry_policy(policy)

        with patch("time.sleep") as mock_sleep:
            runner._process_next()

        handler.assert_called_once_with(job)
        queue.retry.assert_called_once_with("job-1")
        policy.get_delay.assert_called_once_with(1)
        mock_sleep.assert_called_once_with(0.01)
        queue.enqueue.assert_called_once_with(
            name="my_job",
            payload={"key": "val"},
            depends_on=["dep-1"],
            max_attempts=3,
        )

    def test_process_next_handler_dead_letter_on_exhaustion(self):
        queue = Mock()
        job = MagicMock(spec=Job)
        job.id = "job-1"
        job.name = "my_job"
        job.attempt = 2
        job.payload = {"key": "val"}
        job.max_attempts = 3
        queue.dequeue.return_value = job

        handler = Mock(side_effect=ValueError("fatal error"))

        policy = Mock(spec=RetryPolicy)
        policy.should_retry.return_value = False

        dead_letter = Mock(spec=DeadLetterStore)
        runner = JobRunner(queue, dead_letter)
        runner.register_handler("my_job", handler)
        runner.set_retry_policy(policy)
        runner._process_next()

        dead_letter.store.assert_called_once_with(
            "job-1", "my_job", {"key": "val"}, "fatal error", 2
        )
        queue.fail.assert_called_once_with("job-1", "fatal error")

    def test_process_next_handler_fail_no_retry_not_exhausted(self):
        queue = Mock()
        job = MagicMock(spec=Job)
        job.id = "job-1"
        job.name = "my_job"
        job.attempt = 0
        job.max_attempts = 3
        queue.dequeue.return_value = job

        handler = Mock(side_effect=ValueError("bad data"))

        policy = Mock(spec=RetryPolicy)
        policy.should_retry.return_value = False

        dead_letter = Mock(spec=DeadLetterStore)
        runner = JobRunner(queue, dead_letter)
        runner.register_handler("my_job", handler)
        runner.set_retry_policy(policy)
        runner._process_next()

        queue.fail.assert_called_once_with("job-1", "bad data")
        dead_letter.store.assert_not_called()

    def test_run_sync_no_handler(self):
        queue = Mock()
        job = MagicMock(spec=Job)
        job.name = "unknown"
        runner = JobRunner(queue)

        with pytest.raises(ValueError, match="No handler registered for job type: unknown"):
            runner.run_sync(job)

    def test_run_sync_success(self):
        queue = Mock()
        job = MagicMock(spec=Job)
        job.id = "job-1"
        job.name = "my_job"

        handler = Mock()
        runner = JobRunner(queue)
        runner.register_handler("my_job", handler)
        runner.run_sync(job)

        handler.assert_called_once_with(job)
        queue.complete.assert_called_once_with("job-1")

    def test_run_sync_exception(self):
        queue = Mock()
        job = MagicMock(spec=Job)
        job.id = "job-1"
        job.name = "my_job"

        handler = Mock(side_effect=RuntimeError("crash"))
        runner = JobRunner(queue)
        runner.register_handler("my_job", handler)

        with pytest.raises(RuntimeError, match="crash"):
            runner.run_sync(job)

        queue.fail.assert_called_once_with("job-1", "crash")

    def test_run_loop_processes_multiple(self):
        queue = Mock()

        job1 = MagicMock(spec=Job)
        job1.id = "job-1"
        job1.name = "my_job"

        job2 = MagicMock(spec=Job)
        job2.id = "job-2"
        job2.name = "my_job"

        def endless_dequeue():
            yield job1
            yield job2
            while True:
                yield None

        queue.dequeue.side_effect = endless_dequeue()

        handler_call_count = []

        runner = JobRunner(queue)

        def handler(job):
            handler_call_count.append(job)
            if len(handler_call_count) >= 2:
                runner._running = False

        runner.register_handler("my_job", handler)
        runner._running = True

        with patch("time.sleep") as mock_sleep:
            runner._run_loop(0.01)

        assert len(handler_call_count) == 2
        assert queue.complete.call_count == 2
        assert mock_sleep.call_count >= 2
