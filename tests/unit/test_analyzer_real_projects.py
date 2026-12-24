"""CoverageImpactAnalyzer against real temporary projects, including failure states."""

import json

import pytest

from pytest_coverage_impact.logic.analyzer import CoverageImpactAnalyzer
from pytest_coverage_impact.ml.complexity_model import ComplexityModel

SOURCE = """\
def helper(x):
    if x > 0:
        return x
    return -x


def user(a):
    total = 0
    for i in range(a):
        total += helper(i)
    return total


async def fetch(n):
    return helper(n)


class Box:
    def size(self, items):
        try:
            return len(items)
        except TypeError:
            return 0
"""


class RecordingTelemetry:
    """Telemetry double that records steps and errors."""

    def __init__(self):
        self.steps = []
        self.errors = []
        self.warnings = []

    def step(self, msg):
        self.steps.append(msg)

    def error(self, msg):
        self.errors.append(msg)

    def warning(self, msg):
        self.warnings.append(msg)


class RecordingProgress:
    """Progress monitor double."""

    def __init__(self):
        self.added = []
        self.advanced = 0
        self.descriptions = []
        self.completed = []

    def add_task(self, description, total=None):
        self.added.append(description)
        return len(self.added)

    def update(self, task_id, advance=0, description=None):
        self.advanced += advance

    def update_description(self, task_id, description):
        self.descriptions.append(description)

    def complete_task(self, task_id):
        self.completed.append(task_id)


def coverage_json(path, files):
    """Write a coverage.json with the given {file: (executed, missing)} data."""
    data = {"files": {}, "totals": {"num_statements": 10, "covered_lines": 5, "percent_covered": 50.0}}
    for name, (executed, missing) in files.items():
        total = len(executed) + len(missing)
        data["files"][name] = {
            "executed_lines": executed,
            "missing_lines": missing,
            "summary": {"num_statements": total, "covered_lines": len(executed)},
        }
    path.write_text(json.dumps(data))
    return path


@pytest.fixture
def project(tmp_path):
    """A src-layout project with source and matching coverage data."""
    (tmp_path / "src" / "app").mkdir(parents=True)
    (tmp_path / "src" / "app" / "mod.py").write_text(SOURCE)
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_mod.py").write_text("def test_x():\n    assert True\n")
    coverage = coverage_json(
        tmp_path / "coverage.json",
        {"src/app/mod.py": ([1, 7, 8, 14, 17, 18], [2, 3, 4, 9, 10, 11, 15, 19, 20, 21, 22])},
    )
    return tmp_path, coverage


def test_full_analysis_scores_every_function_including_async(project):
    root, coverage = project
    telemetry = RecordingTelemetry()
    results = CoverageImpactAnalyzer(root, telemetry).analyze(coverage)

    names = {item["function"].split("::")[-1] for item in results["impact_scores"]}
    assert names == {"helper", "user", "fetch", "Box.size"}
    by_name = {item["function"].split("::")[-1]: item for item in results["impact_scores"]}
    assert by_name["helper"]["impact"] == 2
    assert by_name["fetch"]["line"] == 14
    assert set(results["timings"]) == {
        "build_call_graph",
        "load_coverage_data",
        "calculate_impact_scores",
        "estimate_complexity",
        "prioritize_functions",
    }
    assert all(isinstance(seconds, float) and seconds >= 0 for seconds in results["timings"].values())
    assert results["totals"]["percent_covered"] == 50.0
    assert [i["function"].split("::")[-1] for i in results["prioritized"]] == ["helper"]
    assert telemetry.errors == []
    assert len(telemetry.steps) == 5


def test_complexity_scores_cover_all_functions_including_async(project):
    root, coverage = project
    results = CoverageImpactAnalyzer(root, RecordingTelemetry()).analyze(coverage)
    scored = {name.split("::")[-1] for name in results["complexity_scores"]}
    assert scored == {"helper", "user", "fetch", "Box.size"}
    assert all(0.0 <= score <= 1.0 for score in results["complexity_scores"].values())
    assert all(0.0 <= value <= 1.0 for value in results["confidence_scores"].values())


def test_missing_coverage_file_reports_and_raises(project):
    root, _ = project
    telemetry = RecordingTelemetry()
    with pytest.raises(FileNotFoundError, match="Coverage file not found"):
        CoverageImpactAnalyzer(root, telemetry).analyze(root / "nope.json")
    assert telemetry.errors and "nope.json" in telemetry.errors[0]


def test_default_coverage_file_is_the_one_in_the_project_root(project):
    root, _ = project
    results = CoverageImpactAnalyzer(root, RecordingTelemetry()).analyze()
    assert results["impact_scores"]


def test_corrupt_coverage_file_raises_json_error(project):
    root, coverage = project
    coverage.write_text("[1, 2")
    with pytest.raises(json.JSONDecodeError):
        CoverageImpactAnalyzer(root, RecordingTelemetry()).analyze(coverage)


def test_project_without_functions_raises(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "empty.py").write_text("X = 1\n")
    coverage = coverage_json(tmp_path / "coverage.json", {})
    with pytest.raises(ValueError, match="No functions found"):
        CoverageImpactAnalyzer(tmp_path, RecordingTelemetry()).analyze(coverage)


def test_source_with_a_syntax_error_is_skipped(project):
    root, coverage = project
    (root / "src" / "app" / "broken.py").write_text("def nope(:\n")
    results = CoverageImpactAnalyzer(root, RecordingTelemetry()).analyze(coverage)
    assert {i["file"] for i in results["impact_scores"]} == {"app/mod.py"}


def test_ignored_modules_are_left_out(project):
    root, coverage = project
    (root / "src" / "app" / "extra.py").write_text("def extra():\n    return 1\n")
    results = CoverageImpactAnalyzer(root, RecordingTelemetry()).analyze(coverage, ignored_modules=["extra.py"])
    assert all("extra" not in item["function"] for item in results["impact_scores"])


@pytest.mark.parametrize("model", ["missing", "corrupt"])
def test_unusable_model_falls_back_to_the_heuristic(project, model):
    root, coverage = project
    path = root / "model.pkl"
    if model == "corrupt":
        path.write_bytes(b"definitely not a pickle")
    telemetry = RecordingTelemetry()
    results = CoverageImpactAnalyzer(root, telemetry).analyze(coverage, model_path=path)
    assert bool(telemetry.warnings) == (model == "corrupt")
    assert {n.split("::")[-1] for n in results["complexity_scores"]} == {"helper", "user", "fetch", "Box.size"}
    assert results["confidence_scores"] == {}
    assert results["prioritized"]


def test_model_that_loads_but_cannot_predict_falls_back_with_one_warning(project, monkeypatch):
    """A version-mismatched pickle loads fine and then fails on predict; that must not empty the scores."""
    root, coverage = project
    path = root / "model.pkl"
    path.write_bytes(b"placeholder")

    class BrokenModel:
        def predict_with_confidence(self, features, confidence_level):
            raise ValueError("incompatible scikit-learn version")

    monkeypatch.setattr(ComplexityModel, "load", classmethod(lambda cls, model_path: BrokenModel()))
    telemetry = RecordingTelemetry()
    results = CoverageImpactAnalyzer(root, telemetry).analyze(coverage, model_path=path)
    assert len(telemetry.warnings) == 1
    assert "heuristic" in telemetry.warnings[0]
    assert "incompatible scikit-learn version" in telemetry.warnings[0]
    assert {n.split("::")[-1] for n in results["complexity_scores"]} == {"helper", "user", "fetch", "Box.size"}


def test_progress_monitor_receives_updates(project):
    root, coverage = project
    progress = RecordingProgress()
    CoverageImpactAnalyzer(root, RecordingTelemetry()).analyze(coverage, progress_monitor=progress)
    assert any("complexity" in task.lower() for task in progress.added)
    assert progress.completed
    assert any("helper" in text for text in progress.descriptions)


def test_complexity_limit_caps_the_number_of_estimates(project):
    root, coverage = project
    analyzer = CoverageImpactAnalyzer(root, RecordingTelemetry())
    scores = analyzer.analyze(coverage)["impact_scores"]
    complexity, _ = analyzer._estimate_complexities(scores, limit=1)
    assert len(complexity) == 1


def test_functions_whose_file_vanished_are_skipped(project):
    root, coverage = project
    analyzer = CoverageImpactAnalyzer(root, RecordingTelemetry())
    scores = analyzer.analyze(coverage)["impact_scores"]
    (root / "src" / "app" / "mod.py").unlink()
    complexity, confidence = analyzer._estimate_complexities(scores)
    assert complexity == {} and confidence == {}


def test_function_missing_at_recorded_line_gets_no_score(project):
    root, coverage = project
    analyzer = CoverageImpactAnalyzer(root, RecordingTelemetry())
    items = [{"file": "app/mod.py", "line": 3, "function": "app/mod.py::ghost", "impact": 0}]
    complexity, _ = analyzer._estimate_complexities(items)
    assert complexity == {}


@pytest.mark.parametrize(
    ("lower", "upper", "expected"),
    [(0.1, 0.3, 0.8), (0.0, 2.0, 0.0), (0.5, 0.5, 1.0), (None, 0.5, None), (0.5, None, None)],
)
def test_confidence_is_one_minus_interval_width_clamped(lower, upper, expected):
    scores = {}
    CoverageImpactAnalyzer._update_confidence_scores(scores, "f", lower, upper)
    assert scores.get("f") == (pytest.approx(expected) if expected is not None else None)


def test_ast_cache_is_reused_then_cleared_after_analysis(project):
    root, coverage = project
    analyzer = CoverageImpactAnalyzer(root, RecordingTelemetry())
    target = root / "src" / "app" / "mod.py"
    first = analyzer._get_ast_tree(target)
    assert analyzer._get_ast_tree(target) is first
    analyzer.analyze(coverage)
    assert analyzer._ast_cache == {}


def test_unparseable_file_has_no_ast_and_is_not_cached(tmp_path):
    bad = tmp_path / "bad.py"
    bad.write_text("def (:\n")
    analyzer = CoverageImpactAnalyzer(tmp_path, RecordingTelemetry(), source_dir=tmp_path)
    assert analyzer._get_ast_tree(bad) is None
    assert bad not in analyzer._ast_cache


@pytest.mark.parametrize(
    ("layout", "expected"),
    [
        ("proj/proj/a.py", "proj"),
        ("src/a.py", "src"),
        ("lib/a.py", "lib"),
        ("a.py", "."),
        ("src/test_only.py", "."),
    ],
)
def test_source_directory_detection(tmp_path, layout, expected):
    root = tmp_path / "proj"
    target = root / layout.removeprefix("proj/") if layout.startswith("proj/") else root / layout
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("def f():\n    return 1\n")
    analyzer = CoverageImpactAnalyzer(root, RecordingTelemetry())
    found = analyzer.source_dir.relative_to(root.resolve())
    assert str(found) == expected


def test_explicit_source_dir_is_respected(tmp_path):
    other = tmp_path / "elsewhere"
    other.mkdir()
    assert CoverageImpactAnalyzer(tmp_path, RecordingTelemetry(), source_dir=other).source_dir == other


def test_cli_model_path_resolves_files_and_directories_relative_to_root(tmp_path):
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "complexity_model_v1.0.pkl").write_bytes(b"x")
    (tmp_path / "models" / "complexity_model_v1.3.pkl").write_bytes(b"x")
    analyzer = CoverageImpactAnalyzer(tmp_path, RecordingTelemetry(), source_dir=tmp_path)
    assert analyzer.get_model_path("models").name == "complexity_model_v1.3.pkl"
    assert analyzer.get_model_path("models/complexity_model_v1.0.pkl").name == "complexity_model_v1.0.pkl"
    assert analyzer.get_model_path("models/absent.pkl") is None


def test_default_model_path_is_the_bundled_model(tmp_path, monkeypatch):
    monkeypatch.delenv("PYTEST_COVERAGE_IMPACT_MODEL_PATH", raising=False)
    analyzer = CoverageImpactAnalyzer(tmp_path, RecordingTelemetry(), source_dir=tmp_path)
    assert analyzer.get_model_path().name.startswith("complexity_model_v")


def test_project_trained_model_beats_the_bundled_one(tmp_path, monkeypatch):
    monkeypatch.delenv("PYTEST_COVERAGE_IMPACT_MODEL_PATH", raising=False)
    models = tmp_path / ".coverage_impact" / "models"
    models.mkdir(parents=True)
    (models / "complexity_model_v9.9.pkl").write_bytes(b"x")
    analyzer = CoverageImpactAnalyzer(tmp_path, RecordingTelemetry(), source_dir=tmp_path)
    assert analyzer.get_model_path().name == "complexity_model_v9.9.pkl"
