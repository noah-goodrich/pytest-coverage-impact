"""Plugin hooks and helpers driven with real files and a recording telemetry object."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from pytest_coverage_impact import plugin
from pytest_coverage_impact.plugin import (
    _ensure_json_cov_report,
    pytest_load_initial_conftests,
    pytest_sessionfinish,
    pytest_sessionstart,
)

SOURCE = "def helper(x):\n    return x + 1\n\n\ndef user(a):\n    return helper(a)\n\n\ndef lonely():\n    return 0\n"


class RecordingTelemetry:
    """Telemetry double that records steps, errors and the handshake."""

    def __init__(self):
        self.steps = []
        self.errors = []
        self.console = None
        self.shaken = False

    def step(self, msg):
        self.steps.append(msg)

    def error(self, msg):
        self.errors.append(msg)

    def warning(self, msg):
        self.steps.append(msg)

    def handshake(self):
        self.shaken = True


def make_config(root, telemetry, ini=None, **options):
    """Config stand-in that answers getoption/getini from plain dicts."""
    values = {
        "--coverage-impact": True,
        "--no-coverage-impact": False,
        "--coverage-impact-model-path": None,
        "--coverage-impact-ignore-modules": None,
        "--coverage-impact-json": None,
        "--coverage-impact-html": None,
        "--coverage-impact-top": 20,
    }
    values.update(options)
    ini = ini or {}
    return SimpleNamespace(
        rootdir=root,
        telemetry=telemetry,
        getoption=lambda name, default=None: values.get(name, default),
        getini=lambda name: ini.get(name),
    )


@pytest.fixture
def project(tmp_path):
    """A project with source and a coverage.json that covers only part of it."""
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "mod.py").write_text(SOURCE)
    (tmp_path / "pkg" / "other.py").write_text("def other():\n    return helper_elsewhere()\n")
    coverage = {
        "files": {
            "pkg/mod.py": {
                "executed_lines": [1, 5, 6],
                "missing_lines": [2, 9, 10],
                "summary": {"num_statements": 6, "covered_lines": 3},
            }
        },
        "totals": {"num_statements": 6, "covered_lines": 3, "missing_lines": 3, "percent_covered": 50.0},
    }
    (tmp_path / "coverage.json").write_text(json.dumps(coverage))
    return tmp_path


def test_json_cov_report_is_requested_in_the_parsed_namespace():
    early = SimpleNamespace(
        known_args_namespace=SimpleNamespace(cov_report={"term": None}), rootpath=Path("/root"), stash={}
    )
    args = ["--coverage-impact", "--cov=pkg"]
    _ensure_json_cov_report(args, early)
    assert early.known_args_namespace.cov_report == {"term": None, "json": "/root/coverage.json"}
    assert args[-1] == "--cov-report=json:/root/coverage.json"


def test_json_cov_report_keeps_the_default_terminal_report():
    namespace = SimpleNamespace(cov_report={})
    early = SimpleNamespace(known_args_namespace=namespace, rootpath=Path("/root"), stash={})
    _ensure_json_cov_report(["--coverage-impact"], early)
    assert namespace.cov_report == {"term": None, "json": "/root/coverage.json"}


@pytest.mark.parametrize(
    ("args", "namespace"),
    [
        (["--no-coverage-impact", "--coverage-impact"], SimpleNamespace(cov_report={})),
        (["--cov=pkg"], SimpleNamespace(cov_report={})),
    ],
    ids=["opted-out", "plugin-not-requested"],
)
def test_json_cov_report_untouched_when_not_needed(args, namespace):
    before = list(args)
    _ensure_json_cov_report(args, SimpleNamespace(known_args_namespace=namespace))
    assert args == before
    assert namespace.cov_report == {}


@pytest.mark.parametrize("early", [None, SimpleNamespace(), SimpleNamespace(known_args_namespace=SimpleNamespace())])
def test_json_cov_report_is_not_requested_without_pytest_cov(early):
    """No cov_report option means pytest-cov is absent; an unknown flag would be a usage error."""
    args = ["--coverage-impact"]
    _ensure_json_cov_report(args, early)
    assert args == ["--coverage-impact"]


def test_a_bare_json_report_is_pinned_to_rootdir_and_remembered():
    namespace = SimpleNamespace(cov_report={"json": None})
    stash = {}
    early = SimpleNamespace(
        known_args_namespace=namespace, rootpath=Path("/root"), invocation_params=SimpleNamespace(dir=Path("/root/sub")), stash=stash
    )
    args = ["--coverage-impact", "--cov-report=json"]
    _ensure_json_cov_report(args, early)
    assert args == ["--coverage-impact", "--cov-report=json:/root/coverage.json"]
    assert namespace.cov_report == {"json": "/root/coverage.json"}
    assert stash[plugin._JSON_REPORT_PATH] == Path("/root/coverage.json")


def test_the_json_report_option_goes_before_a_double_dash():
    namespace = SimpleNamespace(cov_report={})
    early = SimpleNamespace(known_args_namespace=namespace, rootpath=Path("/root"), stash={})
    args = ["--coverage-impact", "--", "tests"]
    _ensure_json_cov_report(args, early)
    assert args == ["--coverage-impact", "--cov-report=json:/root/coverage.json", "--", "tests"]


def test_an_html_report_path_containing_json_does_not_count_as_a_json_report():
    namespace = SimpleNamespace(cov_report={"html": "json_html"})
    args = ["--coverage-impact", "--cov-report=html:json_html"]
    early = SimpleNamespace(known_args_namespace=namespace, rootpath=Path("/root"), stash={})
    _ensure_json_cov_report(args, early)
    assert namespace.cov_report == {"html": "json_html", "json": "/root/coverage.json"}
    assert args[-1] == "--cov-report=json:/root/coverage.json"


def test_the_two_token_bare_json_form_is_pinned_too():
    namespace = SimpleNamespace(cov_report={"json": None})
    early = SimpleNamespace(known_args_namespace=namespace, rootpath=Path("/root"), stash={})
    args = ["--coverage-impact", "--cov-report", "json"]
    _ensure_json_cov_report(args, early)
    assert args == ["--coverage-impact", "--cov-report", "json:/root/coverage.json"]


def test_a_user_supplied_json_path_is_kept_and_remembered():
    namespace = SimpleNamespace(cov_report={"json": "build/cov.json"})
    stash = {}
    early = SimpleNamespace(
        known_args_namespace=namespace, rootpath=Path("/root"), invocation_params=SimpleNamespace(dir=Path("/work")), stash=stash
    )
    _ensure_json_cov_report(["--coverage-impact", "--cov-report=json:build/cov.json"], early)
    assert namespace.cov_report == {"json": "build/cov.json"}
    assert stash[plugin._JSON_REPORT_PATH] == Path("/work/build/cov.json")


def test_json_cov_report_leaves_a_non_dict_report_alone():
    namespace = SimpleNamespace(cov_report=["term"])
    _ensure_json_cov_report(["--coverage-impact"], SimpleNamespace(known_args_namespace=namespace))
    assert namespace.cov_report == ["term"]


def test_load_initial_conftests_is_a_wrapper_that_updates_args_before_yielding():
    args = ["--coverage-impact"]
    early = SimpleNamespace(known_args_namespace=SimpleNamespace(cov_report={}))
    wrapper = pytest_load_initial_conftests(args, early)
    next(wrapper)
    assert args[-1].startswith("--cov-report=json:")
    with pytest.raises(StopIteration):
        next(wrapper)


def test_sessionstart_performs_the_handshake_only_when_enabled(tmp_path):
    enabled = SimpleNamespace(config=make_config(tmp_path, None))
    pytest_sessionstart(enabled)
    assert type(enabled.config.telemetry).__name__ == "ProjectTelemetry"

    for options in ({"--coverage-impact": False}, {"--no-coverage-impact": True}):
        config = make_config(tmp_path, "untouched", **options)
        pytest_sessionstart(SimpleNamespace(config=config))
        assert config.telemetry == "untouched"


def test_full_session_finish_reports_through_terminal_and_json(project, capsys):
    telemetry = RecordingTelemetry()
    out = project / "impact.json"
    config = make_config(project, telemetry, **{"--coverage-impact-json": str(out), "--coverage-impact-top": 2})
    pytest_sessionfinish(SimpleNamespace(config=config), 0)

    assert telemetry.errors == []
    assert "Found 4 functions" in telemetry.steps
    assert any(step.startswith("Estimated complexity for") for step in telemetry.steps)
    assert f"JSON report saved to {out}" in telemetry.steps
    data = json.loads(out.read_text())
    assert data["total_functions"] == 4
    assert "Top Functions by Priority" in capsys.readouterr().out


def test_ignore_modules_from_ini_are_split_and_trimmed(project):
    telemetry = RecordingTelemetry()
    config = make_config(project, telemetry, ini={"coverage_impact_ignore_modules": " other.py , missing.py"})
    pytest_sessionfinish(SimpleNamespace(config=config), 0)
    assert "Found 3 functions" in telemetry.steps


def test_cli_ignore_modules_beat_the_ini_value(project):
    telemetry = RecordingTelemetry()
    config = make_config(
        project,
        telemetry,
        ini={"coverage_impact_ignore_modules": "mod.py"},
        **{"--coverage-impact-ignore-modules": "other.py"},
    )
    pytest_sessionfinish(SimpleNamespace(config=config), 0)
    assert "Found 3 functions" in telemetry.steps


def test_cli_model_path_that_does_not_exist_falls_back_to_config(project):
    telemetry = RecordingTelemetry()
    config = make_config(project, telemetry, **{"--coverage-impact-model-path": "nope.pkl"})
    pytest_sessionfinish(SimpleNamespace(config=config), 0)
    assert telemetry.errors == []
    assert any(step.startswith("Prioritized") for step in telemetry.steps)


def test_html_option_is_reported_as_not_implemented(project):
    telemetry = RecordingTelemetry()
    config = make_config(project, telemetry, **{"--coverage-impact-html": "report.html"})
    pytest_sessionfinish(SimpleNamespace(config=config), 0)
    assert telemetry.errors == ["HTML reports coming soon"]
    assert not (project / "report.html").exists()


def test_json_report_to_an_unwritable_path_is_reported(project):
    telemetry = RecordingTelemetry()
    bad = project / "missing_dir" / "impact.json"
    config = make_config(project, telemetry, **{"--coverage-impact-json": str(bad)})
    pytest_sessionfinish(SimpleNamespace(config=config), 0)
    assert len(telemetry.errors) == 1
    assert telemetry.errors[0].startswith("Error generating coverage impact report:")


def test_training_helpers_delegate_to_the_gateway(tmp_path):
    calls = []
    gateway = SimpleNamespace(
        handle_collect_training_data=lambda p: calls.append(("collect", p)),
        handle_train_model=lambda p: calls.append(("train", p)),
        handle_train=lambda: calls.append(("combined", None)),
    )
    plugin._collect_training_data(gateway, str(tmp_path))
    plugin._train_model(gateway, "data.json")
    plugin._train_combined(gateway)
    assert [name for name, _ in calls] == ["collect", "train", "combined"]
    assert calls[0][1] == tmp_path
    assert str(calls[1][1]) == "data.json"
