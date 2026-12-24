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


def test_terminal_report_honours_top_and_html_is_announced_as_unavailable(project):
    """--coverage-impact-top limits the number of rows in the terminal table."""
    result = run(project, "--coverage-impact-top=1", "--coverage-impact-html=out.html")
    result.stdout.fnmatch_lines(["*Top Functions by Priority*", "*Showing top 1 of 4 functions*"])
    result.stdout.fnmatch_lines(["*HTML reports coming soon*"])
    assert not (project.path / "out.html").exists()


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


@pytest.mark.parametrize("model", ["missing.pkl", "corrupt.pkl"])
def test_unusable_model_falls_back_to_default(project, model):
    """A missing or corrupt model on the CLI must not stop the report."""
    (project.path / "corrupt.pkl").write_bytes(b"this is not a pickle")
    result = run(project, "--cov-report=json", f"--coverage-impact-model-path={model}")
    assert result.ret == 0
    result.stdout.fnmatch_lines(["*Top Functions by Priority*"])


def test_syntax_error_in_unimported_module_does_not_break_report(project):
    """Analysed code that cannot be parsed is skipped, other files still report."""
    (project.path / "pkg" / "broken.py").write_text("def broken(:\n")
    result = run(project, "--cov-report=json", "--coverage-impact-json=out.json")
    assert result.ret == 0
    assert {"add", "branchy", "untested", "other_fn"} <= set(functions(project.path / "out.json"))


def test_ignore_modules_from_cli(project):
    """Ignored modules are dropped from the analysis."""
    run(project, "--cov-report=json", "--coverage-impact-json=out.json", "--coverage-impact-ignore-modules=mod.py")
    assert set(functions(project.path / "out.json")) == {"other_fn"}


def test_ignore_modules_from_ini(project):
    """The ini option works the same as the CLI option."""
    project.makeini("[pytest]\ncoverage_impact_ignore_modules = mod.py\n")
    run(project, "--cov-report=json", "--coverage-impact-json=out.json")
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
