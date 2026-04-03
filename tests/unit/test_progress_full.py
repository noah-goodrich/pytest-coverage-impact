from unittest.mock import MagicMock, patch

from pytest_coverage_impact.gateways.progress import ProgressMonitor


def test_progress_monitor_disabled():
    monitor = ProgressMonitor(enabled=False)
    with monitor:
        task_id = monitor.add_task("test", total=10)
        assert task_id is None
        monitor.update(task_id)
        monitor.update_description(task_id, "new")
        monitor.complete_task(task_id)


def test_progress_monitor_enabled():
    mock_console = MagicMock()
    # Provide get_time since Progress relies on it
    mock_console.get_time.return_value = 0.0

    monitor = ProgressMonitor(console=mock_console, enabled=True)

    with patch("pytest_coverage_impact.gateways.progress.Progress") as mock_progress_class:
        mock_progress = mock_progress_class.return_value

        with monitor:
            assert monitor.progress == mock_progress
            task_id = monitor.add_task("test", total=10)
            assert task_id is not None

            monitor.update(task_id, advance=2, description="advancing")
            assert mock_progress.update.called

            monitor.update_description(task_id, "desc only")

            # Mock tasks for complete_task
            mock_task = MagicMock()
            mock_task.total = 10
            mock_progress.tasks = {task_id: mock_task}

            monitor.complete_task(task_id)
            assert mock_progress.update.called


def test_progress_monitor_update_none():
    monitor = ProgressMonitor(enabled=True)
    # Don't start it, so self.progress is None
    monitor.update(None)
    monitor.update_description(None, "x")
    monitor.complete_task(None)


def test_progress_monitor_context_management():
    with patch("pytest_coverage_impact.gateways.progress.Progress") as mock_progress_class:
        monitor = ProgressMonitor(enabled=True)
        with monitor:
            assert mock_progress_class.called
            assert monitor.progress.start.called
        assert monitor.progress.stop.called
