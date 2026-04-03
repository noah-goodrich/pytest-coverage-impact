from unittest.mock import MagicMock, patch

from pytest_coverage_impact.plugin import pytest_sessionfinish


def test_pytest_sessionfinish_exception_handling():
    config = MagicMock()
    config.getoption.side_effect = lambda opt: opt == "--coverage-impact"
    config.rootdir = "/tmp"
    config.telemetry = MagicMock()
    session = MagicMock()
    session.config = config

    with patch("pytest_coverage_impact.plugin.CoverageImpactAnalyzer", side_effect=Exception("Crash!")):
        with patch("pathlib.Path.exists", return_value=True):
            pytest_sessionfinish(session, 0)
            config.telemetry.error.assert_called_with("Error generating coverage impact report: Crash!")


def test_pytest_sessionfinish_missing_coverage_file():
    config = MagicMock()
    config.getoption.side_effect = lambda opt: opt == "--coverage-impact"
    config.rootdir = "/tmp"
    config.telemetry = MagicMock()
    session = MagicMock()
    session.config = config

    with patch("pathlib.Path.exists", return_value=False):
        pytest_sessionfinish(session, 0)
        config.telemetry.error.assert_called_with("coverage.json not found. Run pytest with --cov first.")
