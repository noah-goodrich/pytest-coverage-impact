"""TestAnalyzer against real test files written to a temporary project."""

import ast

import pytest

from pytest_coverage_impact.ml.test_analyzer import TestAnalyzer

TEST_SOURCE = """\
import pytest
from unittest.mock import MagicMock, patch


@pytest.fixture
def thing():
    return 1


@pytest.mark.integration
def test_one(thing, mocker):
    m = MagicMock()
    with patch("os.getcwd"):
        assert m is not None
        assert thing == 1


@pytest.mark.slow()
def test_two():
    self_assert = object()
    assert self_assert


@pytest.mark.e2e
async def test_async(thing):
    assert thing


def helper_not_a_test():
    return 1
"""


@pytest.fixture
def project(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "widgets.py").write_text("def w():\n    return 1\n")
    (tmp_path / "pkg" / "other.py").write_text("def o():\n    return 1\n")
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_widgets.py").write_text(TEST_SOURCE)
    (tests / "test_widgets_extra.py").write_text("def test_x():\n    assert True\n")
    (tests / "test_unrelated.py").write_text("def test_u():\n    assert True\n")
    (tests / "helpers_widgets.py").write_text("X = 1\n")
    (tmp_path / "test_widgets_at_root.py").write_text("def test_r():\n    assert True\n")
    cache = tests / "__pycache__"
    cache.mkdir()
    (cache / "test_cached.py").write_text("")
    return tmp_path


def test_find_test_files_ignores_pycache(project):
    names = sorted(p.name for p in TestAnalyzer.find_test_files(project))
    assert names == ["test_unrelated.py", "test_widgets.py", "test_widgets_at_root.py", "test_widgets_extra.py"]


def test_find_test_files_with_custom_pattern(project):
    assert [p.name for p in TestAnalyzer.find_test_files(project, "helpers_*.py")] == ["helpers_widgets.py"]


def test_functions_map_to_tests_in_test_directories_by_module_name(project):
    tests = TestAnalyzer.find_test_files(project)
    mapped = TestAnalyzer.map_function_to_tests(project / "pkg" / "widgets.py", tests, project)
    assert sorted(p.name for p in mapped) == ["test_widgets.py", "test_widgets_extra.py"]


def test_module_without_tests_maps_to_nothing(project):
    tests = TestAnalyzer.find_test_files(project)
    assert TestAnalyzer.map_function_to_tests(project / "pkg" / "other.py", tests, project) == []


def test_function_outside_the_project_maps_to_nothing(project, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside") / "widgets.py"
    assert TestAnalyzer.map_function_to_tests(outside, TestAnalyzer.find_test_files(project), project) == []


def test_test_files_outside_the_root_are_ignored(project, tmp_path_factory):
    stray = tmp_path_factory.mktemp("stray") / "tests" / "test_widgets.py"
    stray.parent.mkdir()
    stray.write_text("def test_s():\n    assert True\n")
    mapped = TestAnalyzer.map_function_to_tests(project / "pkg" / "widgets.py", [stray], project)
    assert mapped == []


def test_extracted_features_describe_the_test_file(project):
    features = TestAnalyzer.extract_test_complexity(project / "tests" / "test_widgets.py")
    assert features["num_test_cases"] == 3
    assert features["num_assertions"] == 4
    assert features["num_mocks"] >= 2
    assert features["has_integration_marker"] == 1.0
    assert features["has_slow_marker"] == 1.0
    assert features["has_e2e_marker"] == 1.0
    assert features["test_lines"] == 10
    assert features["num_fixtures"] >= 1


def test_plain_test_file_has_no_markers_or_mocks(project):
    features = TestAnalyzer.extract_test_complexity(project / "tests" / "test_unrelated.py")
    assert features["num_test_cases"] == 1
    assert features["num_mocks"] == 0
    assert features["has_integration_marker"] == features["has_slow_marker"] == features["has_e2e_marker"] == 0.0


@pytest.mark.parametrize("content", [b"def broken(:\n", b"\xff\xfe\x00bad"])
def test_unreadable_test_file_yields_all_zero_features(tmp_path, content):
    path = tmp_path / "test_bad.py"
    path.write_bytes(content)
    features = TestAnalyzer.extract_test_complexity(path)
    assert set(features) >= {"test_lines", "num_assertions", "num_test_cases", "num_mocks", "num_fixtures"}
    assert all(value == 0.0 for value in features.values())


def test_missing_test_file_yields_all_zero_features(tmp_path):
    features = TestAnalyzer.extract_test_complexity(tmp_path / "nope.py")
    assert all(value == 0.0 for value in features.values())


@pytest.mark.parametrize(
    ("features", "expected"),
    [
        ({}, 0.0),
        ({"test_lines": 50}, 0.5),
        ({"num_mocks": 2}, 0.2),
        ({"has_integration_marker": 1.0}, 0.3),
        ({"has_e2e_marker": 1.0}, 0.5),
        ({"test_lines": 10, "num_mocks": 1, "has_integration_marker": 1.0, "has_e2e_marker": 1.0}, 1.0),
        ({"test_lines": 500}, 1.0),
    ],
)
def test_complexity_label_formula_is_clamped_to_one(features, expected):
    assert TestAnalyzer.calculate_complexity_label(features) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("decorator", "expected"),
    [
        ("@pytest.mark.slow", 1.0),
        ("@pytest.mark.slow()", 1.0),
        ("@pytest.mark('slow')", 1.0),
        ("@pytest.mark(slow)", 1.0),
        ("@pytest.mark.fast", 0.0),
        ("@pytest.mark('fast')", 0.0),
        ("@something.slow", 0.0),
        ("@something.slow()", 0.0),
        ("@slow", 0.0),
        ("@slow()", 0.0),
    ],
)
def test_marker_detection_shapes(tmp_path, decorator, expected):
    path = tmp_path / "test_m.py"
    path.write_text(f"import pytest\n\n\n{decorator}\ndef test_a():\n    pass\n")
    assert TestAnalyzer.extract_test_complexity(path)["has_slow_marker"] == expected


def test_fixture_decorator_shapes_are_counted(tmp_path):
    path = tmp_path / "test_f.py"
    path.write_text(
        "import pytest\nfrom pytest import fixture\n\n\n"
        "@pytest.fixture\ndef a():\n    return 1\n\n\n"
        "@pytest.fixture(scope='module')\ndef b():\n    return 1\n\n\n"
        "@fixture\ndef c():\n    return 1\n\n\n"
        "@pytest.mark.other\ndef d():\n    return 1\n"
    )


    assert TestAnalyzer._count_fixture_decorators(ast.parse(path.read_text())) == 3.0
