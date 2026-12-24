from unittest.mock import MagicMock, patch

import pytest

from pytest_coverage_impact.plugin import (
    _check_html_report,
    _collect_training_data,
    _resolve_model_path,
    _run_analysis,
    _train_combined,
    _train_model,
    pytest_addoption,
    pytest_configure,
    pytest_sessionfinish,
    pytest_sessionstart,
)


def test_pytest_addoption():
    parser = MagicMock()
    pytest_addoption(parser)
    assert parser.getgroup.called


def test_pytest_configure_training(tmp_path):
    config = MagicMock()
    config.getoption.side_effect = (
        lambda opt: "/tmp/collect" if opt == "--coverage-impact-collect-training-data" else None
    )

    with patch("pytest_coverage_impact.di.container.SensoriaContainer"):
        with patch("pytest_coverage_impact.ml.gateway.MLGateway"):
            with patch("pytest_coverage_impact.plugin._collect_training_data") as mock_collect:
                with pytest.raises(pytest.exit.Exception) as e:
                    pytest_configure(config)
                assert e.value.returncode == 0
                assert mock_collect.called


def test_pytest_configure_train_combined() -> bool:
    config = MagicMock()

    def getopt(opt) -> bool:
        if opt == "--coverage-impact-train":
            return True
        return None

    config.getoption.side_effect = getopt

    with patch("pytest_coverage_impact.di.container.SensoriaContainer"):
        with patch("pytest_coverage_impact.ml.gateway.MLGateway"):
            with patch("pytest_coverage_impact.plugin._train_combined") as mock_train:
                with pytest.raises(pytest.exit.Exception) as e:
                    pytest_configure(config)
                assert e.value.returncode == 0
                assert mock_train.called


@patch("pytest_coverage_impact.plugin.SensoriaContainer")
def test_pytest_sessionstart_with_telemetry(mock_container_class):
    config = MagicMock()
    # True for --coverage-impact, False for --no-coverage-impact
    config.getoption.side_effect = lambda opt: opt == "--coverage-impact"
    mock_telemetry = MagicMock()
    config.telemetry = mock_telemetry
    session = MagicMock()
    session.config = config
    mock_container_class.return_value.get.return_value = mock_telemetry

    pytest_sessionstart(session)
    assert mock_telemetry.handshake.called


def test_pytest_sessionfinish_missing_coverage(tmp_path):
    config = MagicMock()
    # enable impact, not --no-coverage-impact
    config.getoption.side_effect = lambda opt: opt == "--coverage-impact"
    config.rootdir = tmp_path
    config.telemetry = MagicMock()
    session = MagicMock()
    session.config = config

    # coverage.json doesn't exist
    pytest_sessionfinish(session, 0)
    config.telemetry.error.assert_called_once()


def test_run_analysis_no_ignore(tmp_path):
    analyzer = MagicMock()
    config = MagicMock()
    config.getoption.return_value = None  # ignore modules
    config.getini.return_value = None

    # Mock return value structure properly
    analyzer.analyze.return_value = {
        "call_graph": MagicMock(),
        "impact_scores": {},
        "prioritized": [],
        "timings": {"total": 0},
    }

    _run_analysis(analyzer, tmp_path / "cov.json", None, config)
    assert analyzer.analyze.called


def test_helpers_delegation():
    gateway = MagicMock()
    _collect_training_data(gateway, "/path")
    assert gateway.handle_collect_training_data.called

    _train_model(gateway, "/path")
    assert gateway.handle_train_model.called

    _train_combined(gateway)
    assert gateway.handle_train.called


def test_resolve_model_path_helper():
    analyzer = MagicMock()
    _resolve_model_path(analyzer, "cli")
    assert analyzer.get_model_path.called


def test_check_html_report_notify():
    config = MagicMock()
    config.getoption.return_value = "/path/html"
    config.telemetry = MagicMock()
    _check_html_report(config)
    assert config.telemetry.error.called
