from types import SimpleNamespace
from unittest.mock import MagicMock, patch


from pytest_coverage_impact import plugin


def test_configure_group():
    group = MagicMock()
    plugin._configure_group(group)
    assert group.addoption.called
    assert group.addoption.call_count >= 10  # approximate check


def test_pytest_addoption():
    parser = MagicMock()
    plugin.pytest_addoption(parser)
    assert parser.getgroup.called
    assert parser.addini.called


def test_pytest_configure_hooks(tmp_path):
    config = MagicMock()

    # Test --coverage-impact-collect-training-data
    config.getoption.side_effect = (
        lambda x: str(tmp_path / "collect") if x == "--coverage-impact-collect-training-data" else None
    )
    with patch("pytest_coverage_impact.plugin._collect_training_data") as mock_collect:
        assert plugin.pytest_cmdline_main(config) == 0
        assert mock_collect.called


def test_pytest_configure_train_hooks(tmp_path):
    config = MagicMock()
    # Test --coverage-impact-train-model
    config.getoption.side_effect = (
        lambda x: str(tmp_path / "train.json") if x == "--coverage-impact-train-model" else None
    )

    with patch("pytest_coverage_impact.plugin._train_model") as mock_train:
        assert plugin.pytest_cmdline_main(config) == 0
        assert mock_train.called


def test_pytest_configure_combined_hooks():
    config = MagicMock()
    config.getoption.side_effect = lambda x: True if x == "--coverage-impact-train" else None

    with patch("pytest_coverage_impact.plugin._train_combined") as mock_train_comb:
        assert plugin.pytest_cmdline_main(config) == 0
        assert mock_train_comb.called


def test_pytest_sessionstart():
    session = MagicMock()
    # Case 1: Disabled (--coverage-impact False)
    session.config.getoption.return_value = False
    plugin.pytest_sessionstart(session)
    # Shouldn't access telemetry

    # Case 2: Disabled by --no-coverage-impact
    session.config.getoption.side_effect = lambda opt, default=False: True if opt == "--no-coverage-impact" else default
    plugin.pytest_sessionstart(session)
    # Shouldn't access telemetry

    # Case 3: Enabled, no telemetry (--coverage-impact True, --no-coverage-impact False)
    session.config.getoption.side_effect = (
        lambda opt, default=False: True
        if opt == "--coverage-impact"
        else (False if opt == "--no-coverage-impact" else default)
    )
    if hasattr(session.config, "telemetry"):
        del session.config.telemetry

    with patch("pytest_coverage_impact.di.container.SensoriaContainer.get", return_value=MagicMock()):
        plugin.pytest_sessionstart(session)
        assert hasattr(session.config, "telemetry")


def test_pytest_sessionfinish_missing_coverage(tmp_path):
    config = MagicMock()
    config.getoption.side_effect = (
        lambda opt, default=False: True
        if opt == "--coverage-impact"
        else (False if opt == "--no-coverage-impact" else default)
    )
    config.rootdir = tmp_path
    config.telemetry = MagicMock()
    session = MagicMock()
    session.config = config

    # coverage.json missing
    plugin.pytest_sessionfinish(session, 0)
    config.telemetry.error.assert_called_with("coverage.json not found. Run pytest with --cov first.")


def test_pytest_sessionfinish_run_analysis_exception(tmp_path):
    config = MagicMock()
    config.getoption.side_effect = (
        lambda opt, default=False: True
        if opt == "--coverage-impact"
        else (False if opt == "--no-coverage-impact" else default)
    )
    config.rootdir = tmp_path
    config.telemetry = MagicMock()
    session = MagicMock()
    session.config = config

    (tmp_path / "coverage.json").touch()

    # Force exception during analysis
    with patch("pytest_coverage_impact.plugin.CoverageImpactAnalyzer", side_effect=Exception("Exploded")):
        plugin.pytest_sessionfinish(session, 0)
        assert config.telemetry.error.called


def test_pytest_load_initial_conftests():
    args = ["--coverage-impact"]
    early = SimpleNamespace(known_args_namespace=SimpleNamespace(cov_report={}))
    next(plugin.pytest_load_initial_conftests(args, early))
    assert any(a.startswith("--cov-report=json") for a in args)

    args2 = ["--coverage-impact", "--cov-report=json:out.json"]
    early2 = SimpleNamespace(known_args_namespace=SimpleNamespace(cov_report={"json": "out.json"}))
    next(plugin.pytest_load_initial_conftests(args2, early2))
    assert args2 == ["--coverage-impact", "--cov-report=json:out.json"]


def test_pytest_load_initial_conftests_no_coverage_impact_disables():
    """When --no-coverage-impact is passed, do not add --cov-report=json even if --coverage-impact is in addopts."""
    args = ["--coverage-impact", "--no-coverage-impact"]
    early = SimpleNamespace(known_args_namespace=SimpleNamespace(cov_report={}))
    next(plugin.pytest_load_initial_conftests(args, early))
    assert args == ["--coverage-impact", "--no-coverage-impact"]
