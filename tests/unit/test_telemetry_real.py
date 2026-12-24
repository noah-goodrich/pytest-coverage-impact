"""ProjectTelemetry writing to a real console buffer and a real log file."""

import logging
import uuid
from io import StringIO

import pytest
from rich.console import Console

from pytest_coverage_impact.interface.telemetry import ProjectTelemetry, TelemetryPort


@pytest.fixture
def telemetry():
    """Telemetry with a unique logger and log file, cleaned up afterwards."""
    name = f"pci-test-{uuid.uuid4().hex[:8]}"
    instance = ProjectTelemetry(name, "blue", "Hello Sensors")
    buffer = StringIO()
    instance.console = Console(file=buffer, width=120, force_terminal=False, color_system=None)
    instance.buffer = buffer
    yield instance
    for handler in list(instance.logger.handlers):
        handler.close()
        instance.logger.removeHandler(handler)
    instance.log_file.unlink(missing_ok=True)


def log_text(instance):
    for handler in instance.logger.handlers:
        handler.flush()
    return instance.log_file.read_text()


def test_it_satisfies_the_telemetry_port(telemetry):
    assert isinstance(telemetry, TelemetryPort)


def test_log_file_name_is_derived_from_the_project_name(telemetry):
    assert telemetry.log_file.name == telemetry.project_name.lower().replace("-", "_") + ".log"


def test_handshake_prints_a_banner_and_logs_the_session(telemetry):
    telemetry.handshake()
    assert "Hello Sensors" in telemetry.buffer.getvalue()
    assert telemetry.project_name in telemetry.buffer.getvalue()
    assert f"Session started for {telemetry.project_name}" in log_text(telemetry)


def test_step_error_and_warning_print_and_log(telemetry):
    telemetry.step("did a thing")
    telemetry.error("broke a thing")
    telemetry.warning("odd thing")
    output = telemetry.buffer.getvalue()
    assert "did a thing" in output
    assert "Error: broke a thing" in output
    assert "Warning: odd thing" in output
    logged = log_text(telemetry)
    assert "INFO - did a thing" in logged
    assert "ERROR - broke a thing" in logged
    assert "WARNING - odd thing" in logged


def test_debug_is_logged_only_when_the_level_allows(telemetry):
    telemetry.debug("hidden")
    assert "hidden" not in log_text(telemetry)
    telemetry.logger.setLevel(logging.DEBUG)
    telemetry.debug("shown")
    assert "DEBUG - shown" in log_text(telemetry)
    assert telemetry.buffer.getvalue() == ""


def test_ask_returns_stripped_input_or_the_default(telemetry, monkeypatch):
    answers = iter(["  typed  ", "   "])
    monkeypatch.setattr(telemetry.console, "input", lambda *a, **k: next(answers))
    assert telemetry.ask("Name") == "typed"
    assert telemetry.ask("Name", default="fallback") == "fallback"


def test_ask_with_blank_answer_and_no_default_is_empty(telemetry, monkeypatch):
    monkeypatch.setattr(telemetry.console, "input", lambda *a, **k: "")
    assert telemetry.ask("Name") == ""


def test_ask_passes_password_mode_to_the_console(telemetry, monkeypatch):
    seen = {}

    def fake_input(prompt, **kwargs):
        seen.update(kwargs)
        return "secret"

    monkeypatch.setattr(telemetry.console, "input", fake_input)
    assert telemetry.ask("Token", password=True) == "secret"
    assert seen == {"password": True}


@pytest.mark.parametrize(("typed", "expected"), [("y", True), ("n", False), ("", True)])
def test_confirm_reads_a_real_yes_no_answer(telemetry, monkeypatch, typed, expected):
    telemetry.console = Console(file=StringIO(), force_terminal=False)
    monkeypatch.setattr("sys.stdin", StringIO(typed + "\n"))
    assert telemetry.confirm("Proceed?", default=True) is expected
