"""Pytest plugin for coverage impact analysis."""

from pathlib import Path
from typing import Generator

import pytest

from pytest_coverage_impact.logic.analyzer import CoverageImpactAnalyzer
from pytest_coverage_impact.core.config import get_model_path
from pytest_coverage_impact.ml.gateway import MLGateway
from pytest_coverage_impact.gateways.progress import ProgressMonitor
from pytest_coverage_impact.gateways.reporters import TerminalReporter, JSONReporter
from pytest_coverage_impact.di.container import SensoriaContainer


_JSON_REPORT_PATH = pytest.StashKey[Path]()


@pytest.hookimpl(hookwrapper=True)
def pytest_load_initial_conftests(args: list[str], early_config: pytest.Config) -> Generator[None, None, None]:
    """Make sure pytest-cov writes coverage.json when --coverage-impact is used.

    This is a wrapper so it runs before pytest-cov's own (tryfirst) hook, which reads
    the already parsed options and ignores anything appended to ``args`` afterwards.
    """
    _ensure_json_cov_report(args, early_config)
    yield


def _ensure_json_cov_report(args, early_config=None):
    """Request a json coverage report in a known place unless the run opts out.

    Without pytest-cov there is no ``cov_report`` option, so nothing is added and the
    plugin later explains that coverage.json is missing.
    """
    # Do not add coverage report when coverage-impact is disabled via --no-coverage-impact
    if "--no-coverage-impact" in args or "--coverage-impact" not in args:
        return
    # pytest-cov reads the parsed namespace, not args, so that is what must change
    cov_report = getattr(getattr(early_config, "known_args_namespace", None), "cov_report", None)
    if isinstance(cov_report, dict):
        _request_json_report(args, cov_report, early_config)


def _request_json_report(args: list[str], cov_report: dict, early_config) -> None:
    """Make ``cov_report`` (pytest-cov's parsed option) ask for json at a known path"""
    invocation_dir = Path(getattr(getattr(early_config, "invocation_params", None), "dir", Path.cwd()))
    default_path = str(Path(getattr(early_config, "rootpath", None) or invocation_dir) / "coverage.json")

    if "json" not in cov_report:
        # pytest-cov reads the namespace now and pytest re-parses args later; both must agree.
        # Options after a bare ``--`` would be read as paths, so insert before it.
        args.insert(args.index("--") if "--" in args else len(args), f"--cov-report=json:{default_path}")
        if not cov_report:
            # an empty dict would suppress pytest-cov default terminal report
            cov_report["term"] = None
        cov_report["json"] = default_path
    elif cov_report["json"] is None:
        # a bare json report would land in the current directory (or the .coveragerc path)
        cov_report["json"] = default_path
        _pin_bare_json_args(args, default_path)

    stash = getattr(early_config, "stash", None)
    if stash is not None:
        stash[_JSON_REPORT_PATH] = invocation_dir / cov_report["json"]


def _pin_bare_json_args(args: list[str], path: str) -> None:
    """Give a bare ``--cov-report=json`` (or ``--cov-report json``) argument an explicit path"""
    for i, arg in enumerate(args):
        if arg == "--cov-report=json":
            args[i] = f"--cov-report=json:{path}"
        elif arg == "--cov-report" and args[i + 1 : i + 2] == ["json"]:
            args[i + 1] = f"json:{path}"


def _coverage_json_path(config) -> Path:
    """Where the json coverage report is: the requested path, else rootdir/coverage.json."""
    stash = getattr(config, "stash", None)
    if stash is not None and _JSON_REPORT_PATH in stash:
        return stash[_JSON_REPORT_PATH]
    return Path(config.rootdir) / "coverage.json"


def _configure_group(group) -> None:
    """Configure arguments for the coverage-impact group

    Helper to resolve Law of Demeter violations (group.addoption).
    """
    group.addoption(
        "--coverage-impact",
        action="store_true",
        default=False,
        help="Enable coverage impact analysis with ML complexity estimation",
    )

    group.addoption(
        "--no-coverage-impact",
        action="store_true",
        default=False,
        help="Disable coverage impact (e.g. when enabled via addopts)",
    )

    group.addoption(
        "--coverage-impact-json",
        action="store",
        default=None,
        metavar="PATH",
        help="Output coverage impact analysis as JSON to the specified path",
    )

    group.addoption(
        "--coverage-impact-html",
        action="store",
        default=None,
        metavar="PATH",
        help="Output coverage impact analysis as HTML report to the specified path",
    )

    group.addoption(
        "--coverage-impact-top",
        action="store",
        type=int,
        default=20,
        metavar="N",
        help="Show top N functions by priority (default: 20)",
    )

    group.addoption(
        "--coverage-impact-model-path",
        action="store",
        default=None,
        metavar="PATH",
        help="Path to ML model file (overrides pytest.ini config and env var)",
    )

    group.addoption(
        "--coverage-impact-ignore-modules",
        action="store",
        default=None,
        metavar="MODULES",
        help="Comma-separated list of modules/files to ignore in analysis (e.g. telemetry.py,utils.py)",
    )

    group.addoption(
        "--coverage-impact-feedback",
        action="store_true",
        default=False,
        help="Enable interactive feedback collection for ML model improvement",
    )

    group.addoption(
        "--coverage-impact-feedback-stats",
        action="store_true",
        default=False,
        help="Show feedback statistics",
    )

    group.addoption(
        "--coverage-impact-retrain",
        action="store_true",
        default=False,
        help="Retrain ML model with accumulated feedback data",
    )

    group.addoption(
        "--coverage-impact-collect-training-data",
        action="store",
        default=None,
        metavar="PATH",
        help="Collect training data from codebase and save to JSON file",
    )

    group.addoption(
        "--coverage-impact-train-model",
        action="store",
        default=None,
        metavar="TRAINING_DATA_JSON",
        help="Train ML model from training data JSON file. Model saved to .coverage_impact/models/",
    )

    group.addoption(
        "--coverage-impact-train",
        action="store_true",
        default=False,
        help="Collect training data and train model in one command. Auto-increments versions.",
    )


BANNER = r"""
    ____
   / ___|_____   _____ _ __ __ _  __ _  ___
  | |   / _ \ \ / / _ \ '__/ _` |/ _` |/ _ \
  | |__| (_) \ V /  __/ | | (_| | (_| |  __/
   \____\___/ \_/ \___|_|  \__,_|\__, |\___|
                                 |___/
       [ COVERAGE IMPACT ANALYZER ]
"""


def pytest_addoption(parser: pytest.Parser) -> None:
    """Add command-line options for coverage impact plugin"""
    group = parser.getgroup("coverage-impact", f"{BANNER}\nCoverage impact analysis with ML complexity estimation")
    _configure_group(group)

    # Register ini option for model path configuration
    parser.addini(
        "coverage_impact_model_path",
        "Path to ML complexity model file (relative to project root or absolute)",
        type="string",
        default=None,
    )

    parser.addini(
        "coverage_impact_ignore_modules",
        "Comma-separated list of modules/files to ignore in analysis",
        type="string",
        default=None,
    )


def pytest_configure(config: pytest.Config) -> None:
    """Register plugin when --coverage-impact flag is used"""
    # Register markers
    config.addinivalue_line(
        "markers",
        "coverage_impact: marks tests as part of coverage impact analysis",
    )


def pytest_cmdline_main(config: pytest.Config):
    """Run the training and data-collection commands instead of a test session.

    Returning an exit code here ends pytest cleanly. Doing the work in pytest_configure
    and calling pytest.exit would print an "Exit: ..." interruption banner on success.
    """
    gateway = MLGateway(config)
    collect_path = config.getoption("--coverage-impact-collect-training-data")  # pylint: disable=clean-arch-demeter
    train_data_path = config.getoption("--coverage-impact-train-model")
    train_all = config.getoption("--coverage-impact-train")
    if not (collect_path or train_data_path or train_all):
        return None

    try:
        if collect_path:
            _collect_training_data(gateway, collect_path)
        elif train_data_path:
            _train_model(gateway, train_data_path)
        else:
            _train_combined(gateway)
    except pytest.exit.Exception as exc:
        # the gateway has already told the user what went wrong
        return exc.returncode if exc.returncode is not None else 1
    return 0


def pytest_sessionstart(session: pytest.Session) -> None:
    """Stellar Handshake: Sensoria Calibration"""
    if not session.config.getoption("--coverage-impact"):  # pylint: disable=clean-arch-demeter
        return
    if session.config.getoption("--no-coverage-impact"):  # pylint: disable=clean-arch-demeter
        return

    container = SensoriaContainer()
    telemetry = container.get("TelemetryPort")
    telemetry.handshake()
    session.config.telemetry = telemetry


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Generate coverage impact report after test session"""
    config = session.config

    # Simple usage to avoid unused-argument warning
    if exitstatus != 0:
        pass

    if not config.getoption("--coverage-impact"):
        return
    if config.getoption("--no-coverage-impact"):
        return

    try:
        telemetry = session.config.telemetry

        # Determine project root
        project_root = Path(config.rootdir)

        # Check if we have coverage data
        coverage_file = _coverage_json_path(config)
        if not coverage_file.exists():
            telemetry.error("coverage.json not found. Run pytest with --cov first.")
            return

        # Create analyzer and get model path
        analyzer = CoverageImpactAnalyzer(project_root, telemetry)

        # Get model path (CLI > config system)
        cli_model_path = config.getoption("--coverage-impact-model-path")
        model_path = _resolve_model_path(analyzer, cli_model_path) if cli_model_path else None

        if not model_path:
            # Fallback to config system
            model_path = get_model_path(config, project_root)

        _run_analysis(analyzer, coverage_file, model_path, config)

    # JUSTIFICATION: Top-level entry point must catch all exceptions to prevent crash dump
    except Exception as e:  # pylint: disable=broad-exception-caught
        # JUSTIFICATION: Report generation should not crash the test session
        telemetry = getattr(config, "telemetry", None)
        if telemetry:
            telemetry.error(f"Error generating coverage impact report: {e}")
        else:
            print(f"Error generating coverage impact report: {e}")


def _collect_training_data(gateway, collect_path):
    """Helper to collect training data via gateway"""
    gateway.handle_collect_training_data(Path(collect_path))


def _train_model(gateway, train_data_path):
    """Helper to train model via gateway"""
    gateway.handle_train_model(Path(train_data_path))


def _train_combined(gateway):
    """Helper to run combined training via gateway"""
    gateway.handle_train()


def _run_analysis(analyzer, coverage_file, model_path, config):
    """Run the analysis steps"""
    # Create progress monitor for analysis
    with ProgressMonitor(enabled=True) as progress:
        telemetry = getattr(config, "telemetry", None)
        if telemetry:
            telemetry.step("Analyzing coverage impact...")

        # Get ignored modules config (CLI > kwarg > default)
        ignore_str = config.getoption("--coverage-impact-ignore-modules")
        if not ignore_str:
            ignore_str = config.getini("coverage_impact_ignore_modules")

        ignored_modules = [m.strip() for m in ignore_str.split(",")] if ignore_str else None

        # Perform analysis with model path and progress monitor
        results = analyzer.analyze(
            coverage_file, model_path=model_path, progress_monitor=progress, ignored_modules=ignored_modules
        )

        call_graph = results["call_graph"]
        impact_scores = results["impact_scores"]
        complexity_scores = results.get("complexity_scores", {})
        prioritized = results["prioritized"]

        if telemetry:
            # Unresolved call targets (builtins, third-party calls) are in the graph without a file
            defined = sum(1 for data in call_graph.graph.values() if data["file"])
            telemetry.step(f"Found {defined} functions")
            telemetry.step(f"Calculated scores for {len(impact_scores)} functions")

            if complexity_scores:
                telemetry.step(f"Estimated complexity for {len(complexity_scores)} functions")

            telemetry.step(f"Prioritized {len(prioritized)} functions")

    _generate_terminal_report(config, results, prioritized)
    _generate_json_report(config, impact_scores)
    _check_html_report(config)


def _resolve_model_path(analyzer, cli_model_path):
    """Helper to resolve model path via analyzer"""
    return analyzer.get_model_path(cli_model_path)


def _run_terminal_reporter(reporter, results, prioritized, top_n):
    """Helper to run terminal reporter"""
    reporter.print_timings(results.get("timings", {}))
    reporter.generate_report(
        prioritized,
        top_n=top_n,
        totals=results.get("totals"),
        files=results.get("files"),
    )


def _run_json_reporter(json_reporter, impact_scores, json_path):
    """Helper to generate JSON report"""
    json_reporter.generate_report(impact_scores, Path(json_path))


def _generate_terminal_report(config, results, prioritized):
    """Generate and print the terminal report"""
    telemetry = getattr(config, "telemetry", None)
    top_n = config.getoption("--coverage-impact-top", default=20)
    reporter = TerminalReporter(telemetry.console if telemetry else None)
    _run_terminal_reporter(reporter, results, prioritized, top_n)


def _generate_json_report(config, impact_scores):
    """Generate and save the JSON report if requested"""
    json_path = config.getoption("--coverage-impact-json")
    if json_path:
        json_reporter = JSONReporter()
        _run_json_reporter(json_reporter, impact_scores, json_path)
        telemetry = getattr(config, "telemetry", None)
        if telemetry:
            telemetry.step(f"JSON report saved to {json_path}")


def _check_html_report(config):
    """Check and notify about HTML report status"""
    html_path = config.getoption("--coverage-impact-html")
    if html_path:
        telemetry = getattr(config, "telemetry", None)
        if telemetry:
            telemetry.error("HTML reports coming soon")
