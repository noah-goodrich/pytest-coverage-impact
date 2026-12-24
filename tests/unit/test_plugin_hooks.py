import typing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from pytest_coverage_impact.plugin import (
    _configure_group,
    _generate_terminal_report,
    _run_analysis,
    pytest_addoption,
    pytest_cmdline_main,
    pytest_configure,
    pytest_load_initial_conftests,
    pytest_sessionfinish,
    pytest_sessionstart,
)


def test_pytest_load_initial_conftests_no_impact():
    args = ["--other"]
    next(pytest_load_initial_conftests(args, None))
    assert args == ["--other"]


def test_pytest_load_initial_conftests_with_impact():
    args = ["--coverage-impact"]
    early = SimpleNamespace(known_args_namespace=SimpleNamespace(cov_report={}))
    next(pytest_load_initial_conftests(args, early))
    assert any(a.startswith("--cov-report=json") for a in args)


def test_pytest_load_initial_conftests_no_coverage_impact():
    """--no-coverage-impact disables the plugin; do not add --cov-report=json."""
    args = ["--coverage-impact", "--no-coverage-impact"]
    early = SimpleNamespace(known_args_namespace=SimpleNamespace(cov_report={}))
    next(pytest_load_initial_conftests(args, early))
    assert args == ["--coverage-impact", "--no-coverage-impact"]
    assert early.known_args_namespace.cov_report == {}


def test_pytest_load_initial_conftests_already_has_json():
    args = ["--coverage-impact", "--cov-report=json:out.json"]
    early = SimpleNamespace(known_args_namespace=SimpleNamespace(cov_report={"json": "out.json"}))
    next(pytest_load_initial_conftests(args, early))
    assert args == ["--coverage-impact", "--cov-report=json:out.json"]
    assert early.known_args_namespace.cov_report == {"json": "out.json"}


def test_configure_group():
    group = MagicMock()
    _configure_group(group)
    assert group.addoption.called


def test_pytest_addoption():
    parser = MagicMock()
    pytest_addoption(parser)
    assert parser.getgroup.called
    assert parser.addini.called


def test_pytest_configure_standard():
    config = MagicMock()
    pytest_configure(config)
    assert config.addinivalue_line.called


@patch("pytest_coverage_impact.plugin._collect_training_data")
@patch("pytest_coverage_impact.plugin.MLGateway")
def test_cmdline_main_collect_returns_zero_without_raising(mock_gateway_class, mock_collect):
    config = MagicMock()
    config.getoption.side_effect = (
        lambda opt: "/tmp/data.json" if opt == "--coverage-impact-collect-training-data" else None
    )
    assert pytest_cmdline_main(config) == 0
    mock_collect.assert_called()


@patch("pytest_coverage_impact.plugin.MLGateway")
def test_cmdline_main_does_nothing_for_a_normal_run(mock_gateway_class):
    config = MagicMock()
    config.getoption.return_value = None
    assert pytest_cmdline_main(config) is None


@patch("pytest_coverage_impact.plugin._train_model", side_effect=pytest.exit.Exception("failed", returncode=1))
@patch("pytest_coverage_impact.plugin.MLGateway")
def test_cmdline_main_returns_the_exit_code_of_a_failed_run(mock_gateway_class, mock_train):
    config = MagicMock()
    config.getoption.side_effect = lambda opt: "x.json" if opt == "--coverage-impact-train-model" else None
    assert pytest_cmdline_main(config) == 1


@patch("pytest_coverage_impact.plugin.SensoriaContainer")
def test_pytest_sessionstart_with_impact(mock_container_class):
    session = MagicMock()
    session.config.getoption.side_effect = (
        lambda opt, default=False: True
        if opt == "--coverage-impact"
        else (False if opt == "--no-coverage-impact" else default)
    )
    session.config.telemetry = None
    if hasattr(session.config, "telemetry"):
        del session.config.telemetry

    mock_container = mock_container_class.return_value
    mock_telemetry = MagicMock()
    mock_container.get.return_value = mock_telemetry

    pytest_sessionstart(session)
    assert session.config.telemetry == mock_telemetry
    mock_telemetry.handshake.assert_called()


@patch("pytest_coverage_impact.plugin._run_analysis")
@patch("pytest_coverage_impact.plugin.CoverageImpactAnalyzer")
def test_pytest_sessionfinish_standard(mock_analyzer_class, mock_run_analysis):
    config = MagicMock()
    config.getoption.side_effect = (
        lambda opt, default=False: True
        if opt == "--coverage-impact"
        else (False if opt == "--no-coverage-impact" else default)
    )
    config.rootdir = "/tmp"
    config.telemetry = MagicMock()
    session = MagicMock()
    session.config = config

    with patch("pathlib.Path.exists", return_value=True):
        pytest_sessionfinish(session, 0)
        assert mock_run_analysis.called


@patch("pytest_coverage_impact.plugin._run_analysis")
def test_pytest_sessionfinish_skipped_when_no_coverage_impact(mock_run_analysis):
    """When --no-coverage-impact is set, session finish does not run analysis."""
    config = MagicMock()
    config.getoption.side_effect = (
        lambda opt, default=False: True
        if opt == "--coverage-impact"
        else (True if opt == "--no-coverage-impact" else default)
    )
    config.rootdir = "/tmp"
    config.telemetry = MagicMock()
    session = MagicMock()
    session.config = config

    pytest_sessionfinish(session, 0)
    mock_run_analysis.assert_not_called()


@patch("pytest_coverage_impact.plugin.ProgressMonitor")
@patch("pytest_coverage_impact.plugin.TerminalReporter")
@patch("pytest_coverage_impact.plugin.JSONReporter")
def test_run_analysis(mock_json_reporter, mock_term_reporter, mock_progress):
    analyzer = MagicMock()
    analyzer.analyze.return_value = {
        "call_graph": MagicMock(),
        "impact_scores": {},
        "prioritized": [],
        "timings": {},
        "totals": {},
        "files": {},
    }
    config = MagicMock()
    config.getoption.return_value = None
    config.telemetry = MagicMock()

    coverage_file = Path("coverage.json")
    _run_analysis(analyzer, coverage_file, "model.pkl", config)

    assert analyzer.analyze.called
    assert mock_term_reporter.called


def test_generate_terminal_report():
    config = MagicMock()
    config.getoption.return_value = 10
    config.telemetry = MagicMock()
    results = {"timings": {}, "totals": {}, "files": {}}
    prioritized = []

    with patch("pytest_coverage_impact.plugin.TerminalReporter") as mock_reporter_class:
        _generate_terminal_report(config, results, prioritized)
        mock_reporter = mock_reporter_class.return_value
        assert mock_reporter.print_timings.called
        assert mock_reporter.generate_report.called


def test_load_initial_conftests_hook_is_type_hinted():
    hints = typing.get_type_hints(pytest_load_initial_conftests)
    assert hints["args"] == list[str]
    assert hints["early_config"] is pytest.Config
    assert hints["return"] == typing.Generator[None, None, None]
