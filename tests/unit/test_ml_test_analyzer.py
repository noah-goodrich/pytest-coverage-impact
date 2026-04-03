from pytest_coverage_impact.ml.test_analyzer import TestAnalyzer


def test_test_analyzer_edge_cases(tmp_path):
    source_code = """\
from unittest.mock import MagicMock

import pytest

@pytest.fixture
def my_fixture():
    pass

@pytest.mark.parametrize("x", [1, 2])
def test_params(x):
    assert x > 0

class TestSuite:
    def test_method(self):
        mock = MagicMock()
        mock.do_something()
        assert True
"""
    test_file = tmp_path / "test_example.py"
    test_file.write_text(source_code)

    features = TestAnalyzer.extract_test_complexity(test_file)

    assert features["num_test_cases"] >= 2
    assert features["num_fixtures"] >= 0.5
    assert features["num_mocks"] >= 1
    assert features["num_assertions"] >= 2
    assert features["test_lines"] > 0


def test_test_analyzer_empty(tmp_path):
    test_file = tmp_path / "test_empty.py"
    test_file.write_text("")
    features = TestAnalyzer.extract_test_complexity(test_file)
    assert features["num_test_cases"] == 0
    assert features["num_assertions"] == 0


def test_test_analyzer_map_functions(tmp_path):
    root = tmp_path
    src = root / "src"
    src.mkdir()
    func_file = src / "logic.py"
    func_file.write_text("def func(): pass")

    tests = root / "tests"
    tests.mkdir()
    test_file = tests / "test_logic.py"
    test_file.write_text("def test_func(): pass")

    mapping = TestAnalyzer.map_function_to_tests(func_file, [test_file], root)
    assert test_file in mapping


def test_calculate_complexity_label():
    features = {"test_lines": 50.0, "num_mocks": 2.0, "has_integration_marker": 1.0, "has_e2e_marker": 0.0}
    # Formula: (50/100) + (2*0.1) + (1*0.3) + (0*0.5) = 0.5 + 0.2 + 0.3 = 1.0
    label = TestAnalyzer.calculate_complexity_label(features)
    assert label == 1.0
