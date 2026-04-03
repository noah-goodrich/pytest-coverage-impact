import ast
import textwrap
from pathlib import Path

from pytest_coverage_impact.ml.test_analyzer import TestAnalyzer


def test_find_test_files(tmp_path):
    # Create some files
    (tmp_path / "test_a.py").write_text("")
    (tmp_path / "other.py").write_text("")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__/test_b.py").write_text("")

    files = TestAnalyzer.find_test_files(tmp_path)
    assert len(files) == 1
    assert files[0].name == "test_a.py"


def test_map_function_to_tests_complex(tmp_path):
    root = tmp_path
    (root / "src").mkdir()
    func_file = root / "src/logic.py"
    func_file.write_text("")

    (root / "tests").mkdir()
    test_file1 = root / "tests/test_logic.py"
    test_file1.write_text("")
    test_file2 = root / "tests/test_logic_extended.py"
    test_file2.write_text("")
    test_file3 = root / "tests/other_test.py"
    test_file3.write_text("")

    mapping = TestAnalyzer.map_function_to_tests(func_file, [test_file1, test_file2, test_file3], root)
    assert test_file1 in mapping
    assert test_file2 in mapping
    assert test_file3 not in mapping


def test_extract_test_complexity_not_found():
    # Test with non-existent file
    features = TestAnalyzer.extract_test_complexity(Path("non_existent.py"))
    assert features["test_lines"] == 0.0


def test_has_marker_styles():
    # Case 1: @pytest.mark.unit()
    code1 = """
    @pytest.mark.unit()
    def test_one(): pass
    """
    assert TestAnalyzer._has_marker(ast.parse(textwrap.dedent(code1)), "unit") == 1.0

    # Case 2: @pytest.mark("unit")
    code2 = """
    @pytest.mark("unit")
    def test_two(): pass
    """
    assert TestAnalyzer._has_marker(ast.parse(textwrap.dedent(code2)), "unit") == 1.0

    # Case 3: @pytest.mark.unit (no call)
    code3 = """
    @pytest.mark.unit
    def test_three(): pass
    """
    assert TestAnalyzer._has_marker(ast.parse(textwrap.dedent(code3)), "unit") == 1.0

    # Case 4: No marker
    code4 = """
    def test_four(): pass
    """
    assert TestAnalyzer._has_marker(ast.parse(textwrap.dedent(code4)), "unit") == 0.0


def test_has_marker_complex(tmp_path):
    test_file = tmp_path / "test_marker.py"
    test_file.write_text(
        textwrap.dedent("""
        import pytest
        @pytest.mark.integration()
        def test_a(): pass

        @pytest.mark.slow
        def test_b(): pass

        @pytest.mark("e2e")
        def test_c(): pass

        @pytest.mark.unit
        def test_d(): pass
    """).strip()
    )
    features = TestAnalyzer.extract_test_complexity(test_file)
    assert features["has_integration_marker"] == 1.0
    assert features["has_slow_marker"] == 1.0
    assert features["has_e2e_marker"] == 1.0
