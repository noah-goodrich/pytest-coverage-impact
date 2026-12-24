"""sessionfinish error handling, exercised against real files in a temporary project."""

from types import SimpleNamespace

import pytest

from pytest_coverage_impact.plugin import pytest_sessionfinish


class RecordingTelemetry:
    """Minimal telemetry that records what the plugin reports."""

    def __init__(self):
        self.errors = []
        self.steps = []
        self.console = None

    def error(self, msg):
        self.errors.append(msg)

    def step(self, msg):
        self.steps.append(msg)


def make_session(root, telemetry, **options):
    """Build the smallest session object the hook reads from."""
    values = {
        "--coverage-impact": True,
        "--no-coverage-impact": False,
        "--coverage-impact-model-path": None,
    }
    values.update(options)
    config = SimpleNamespace(
        rootdir=root,
        telemetry=telemetry,
        getoption=lambda name, default=None: values.get(name, default),
        getini=lambda name: None,
    )
    return SimpleNamespace(config=config)


def test_missing_coverage_file_is_reported(tmp_path):
    telemetry = RecordingTelemetry()
    pytest_sessionfinish(make_session(tmp_path, telemetry), 0)
    assert telemetry.errors == ["coverage.json not found. Run pytest with --cov first."]
    assert telemetry.steps == []


def test_corrupt_coverage_file_is_reported_without_raising(tmp_path):
    (tmp_path / "coverage.json").write_text("{definitely not json")
    telemetry = RecordingTelemetry()
    pytest_sessionfinish(make_session(tmp_path, telemetry), 1)
    assert len(telemetry.errors) == 1
    assert telemetry.errors[0].startswith("Error generating coverage impact report:")


def test_coverage_file_without_functions_is_reported(tmp_path):
    (tmp_path / "coverage.json").write_text('{"files": {}}')
    telemetry = RecordingTelemetry()
    pytest_sessionfinish(make_session(tmp_path, telemetry), 0)
    assert len(telemetry.errors) == 1
    assert "No functions found" in telemetry.errors[0]


@pytest.mark.parametrize(
    "options",
    [{"--coverage-impact": False}, {"--no-coverage-impact": True}],
    ids=["flag-absent", "explicitly-disabled"],
)
def test_hook_does_nothing_when_disabled(tmp_path, options):
    telemetry = RecordingTelemetry()
    pytest_sessionfinish(make_session(tmp_path, telemetry, **options), 0)
    assert telemetry.errors == []
    assert telemetry.steps == []


def test_error_without_telemetry_is_printed(tmp_path, capsys):
    (tmp_path / "coverage.json").write_text("nope")
    session = make_session(tmp_path, None)
    del session.config.telemetry
    pytest_sessionfinish(session, 0)
    assert "Error generating coverage impact report" in capsys.readouterr().out
