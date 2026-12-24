"""End-to-end plugin tests: a real pytest run over a real temporary project."""

import json

import pytest

pytest_plugins = ["pytester"]

MODULE = """\
def add(a, b):
    return a + b


def branchy(x):
    if x > 0:
        return 1
    return 2


def untested(y):
    for i in range(y):
        if i:
            y += 1
    return y
"""

TESTS = """\
from pkg.mod import add, branchy
from pkg.other import other_fn


def test_add():
    assert add(1, 2) == 3


def test_branchy():
    assert branchy(1) == 1
    assert other_fn() == 1
"""


@pytest.fixture
def project(pytester):
    """A small package with one partially covered module."""
    pkg = pytester.mkpydir("pkg")
    (pkg / "mod.py").write_text(MODULE)
    (pkg / "other.py").write_text("def other_fn():\n    return 1\n")
    pytester.makepyfile(test_mod=TESTS)
    return pytester


def run(project, *args):
    """Run pytest in a subprocess so the entry-point plugin loads for real."""
    return project.runpytest_subprocess("-p", "no:cacheprovider", "--coverage-impact", "--cov=pkg", *args)


def functions(path):
    """Return the function names listed in a JSON impact report."""
    data = json.loads(path.read_text())
    return {entry["function"].split("::")[-1]: entry for entry in data["functions"]}


def test_json_report_is_generated_without_explicit_cov_report(project):
    """--coverage-impact alone must make coverage.json available to the analysis."""
    result = run(project, "--coverage-impact-json=out.json")
    assert result.ret == 0
    result.stdout.no_fnmatch_line("*coverage.json not found*")
    assert (project.path / "coverage.json").exists()
    entries = functions(project.path / "out.json")
    assert set(entries) == {"add", "branchy", "untested", "other_fn"}
    assert entries["untested"]["line"] == 11
    assert entries["add"]["line"] == 1
    assert entries["add"]["file"] == "pkg/mod.py"
    assert entries["untested"]["missing_lines"] > 0


def test_no_coverage_impact_wins_over_coverage_impact(project):
    """--no-coverage-impact disables the banner and the analysis."""
    result = run(project, "--no-coverage-impact", "--cov-report=json")
    assert result.ret == 0
    result.stdout.no_fnmatch_line("*Orbital Sensors Active*")
    result.stdout.no_fnmatch_line("*Top Functions*")


def test_missing_coverage_data_is_reported_not_raised(project):
    """Without --cov the plugin explains what is missing and the run still passes."""
    result = project.runpytest_subprocess("-p", "no:cacheprovider", "--coverage-impact")
    assert result.ret == 0
    result.stdout.fnmatch_lines(["*coverage.json not found. Run pytest with --cov first.*"])


def test_corrupt_coverage_json_is_reported_not_raised(project):
    """A garbage coverage.json becomes an error message, not a crashed session."""
    (project.path / "coverage.json").write_text("{not json")
    result = project.runpytest_subprocess("-p", "no:cacheprovider", "--coverage-impact")
    assert result.ret == 0
    result.stdout.fnmatch_lines(["*Error generating coverage impact report*"])


def test_cli_options_work_together_on_a_messy_project(project):
    """top, html, ignore-modules, a corrupt model and an unparseable file in one run."""
    (project.path / "corrupt.pkl").write_bytes(b"this is not a pickle")
    (project.path / "pkg" / "broken.py").write_text("def broken(:\n")
    result = run(
        project,
        "--cov-report=json",
        "--coverage-impact-json=out.json",
        "--coverage-impact-top=1",
        "--coverage-impact-html=out.html",
        "--coverage-impact-ignore-modules=mod.py",
        "--coverage-impact-model-path=corrupt.pkl",
    )
    assert result.ret == 0
    result.stdout.fnmatch_lines(["*Top Functions by Priority*", "*Showing top 1 of 1 functions*"])
    result.stdout.fnmatch_lines(["*HTML reports coming soon*"])
    assert not (project.path / "out.html").exists()
    assert set(functions(project.path / "out.json")) == {"other_fn"}


def test_collect_training_data_writes_versioned_dataset(project):
    """Collecting training data scans the project, writes a versioned file and exits cleanly."""
    out = project.mkdir("datasets")
    result = project.runpytest_subprocess(
        "-p", "no:cacheprovider", f"--coverage-impact-collect-training-data={out}"
    )
    assert result.ret == 0
    written = list(out.glob("dataset_v*.json"))
    assert len(written) == 1
    assert json.loads(written[0].read_text())


def test_train_model_with_missing_file_reports_error(project):
    """Training from a file that does not exist exits with status 1 and says why."""
    result = project.runpytest_subprocess(
        "-p", "no:cacheprovider", "--coverage-impact-train-model=absent.json"
    )
    assert result.ret == 1
    assert "Training data file not found" in " ".join(result.stdout.str().split())


def test_a_failing_test_still_fails_the_run(project):
    """The report must never turn a red test run green."""
    project.makepyfile(test_red="def test_red():\n    assert False\n")
    result = run(project, "--coverage-impact-json=out.json")
    assert result.ret == pytest.ExitCode.TESTS_FAILED
    result.assert_outcomes(passed=2, failed=1)
    assert (project.path / "out.json").exists()


def test_without_pytest_cov_the_friendly_message_replaces_a_usage_error(project):
    """No pytest-cov means no --cov-report option; the plugin must not invent one."""
    result = project.runpytest_subprocess("-p", "no:cacheprovider", "-p", "no:cov", "--coverage-impact")
    assert result.ret == 0
    result.stdout.fnmatch_lines(["*coverage.json not found*"])
    assert "unrecognized arguments" not in result.stderr.str()


def test_coverage_json_is_found_when_running_from_a_subfolder(project, monkeypatch):
    """The json report goes to rootdir, wherever pytest was started from."""
    sub = project.mkdir("sub")
    monkeypatch.chdir(sub)
    result = project.runpytest_subprocess(
        "-p",
        "no:cacheprovider",
        f"--rootdir={project.path}",
        "--coverage-impact",
        "--cov=pkg",
        "--coverage-impact-json=out.json",
        str(project.path / "test_mod.py"),
    )
    assert result.ret == 0
    result.stdout.no_fnmatch_line("*coverage.json not found*")
    assert (project.path / "coverage.json").exists()
    assert not (sub / "coverage.json").exists()


def test_user_supplied_json_report_path_is_read(project):
    """--cov-report=json:PATH is honoured instead of reporting a missing file."""
    project.mkdir("build")
    result = run(project, "--cov-report=json:build/cov.json", "--coverage-impact-json=out.json")
    assert result.ret == 0
    result.stdout.no_fnmatch_line("*coverage.json not found*")
    assert (project.path / "build" / "cov.json").exists()
    assert set(functions(project.path / "out.json")) == {"add", "branchy", "untested", "other_fn"}


def test_collect_training_data_failure_exits_one_not_internal_error(project):
    """An unwritable output location is a clean failure, not INTERNALERROR."""
    (project.path / "blocker").write_text("a file, not a directory")
    result = project.runpytest_subprocess(
        "-p", "no:cacheprovider", f"--coverage-impact-collect-training-data={project.path / 'blocker' / 'out'}"
    )
    assert result.ret == 1
    assert "INTERNALERROR" not in result.stdout.str() + result.stderr.str()


@pytest.mark.parametrize("mode", ["collect", "train"])
def test_utility_runs_end_without_an_interruption_banner(project, mode):
    """Collect exits 0 and a train that fails on this tiny project exits 1; neither prints 'Exit: ...'."""
    if mode == "collect":
        out = project.mkdir("datasets")
        result = project.runpytest_subprocess("-p", "no:cacheprovider", f"--coverage-impact-collect-training-data={out}")
    else:
        result = project.runpytest_subprocess("-p", "no:cacheprovider", "--coverage-impact-train")
    combined = result.stdout.str() + result.stderr.str()
    assert "Exit:" not in combined
    assert "!!!!" not in combined
    assert result.ret == (0 if mode == "collect" else 1)
