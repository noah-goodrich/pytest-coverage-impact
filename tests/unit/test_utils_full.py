import re
from pathlib import Path
from unittest.mock import MagicMock, patch

from pytest_coverage_impact.gateways.utils import (
    extract_method_name_from_full_name,
    extract_regex_group,
    find_function_node_by_line,
    parse_ast_tree,
)


def test_find_function_node_by_line(tmp_path):
    file_path = tmp_path / "app.py"
    file_path.write_text("def hello():\n    pass\n\ndef world():\n    pass")

    # hello is on line 1
    node = find_function_node_by_line(file_path, 1)
    assert node is not None
    assert node.name == "hello"

    # world is on line 4
    node = find_function_node_by_line(file_path, 4)
    assert node is not None
    assert node.name == "world"

    # Line 2 is inside hello
    node = find_function_node_by_line(file_path, 2)
    assert node is None


def test_parse_ast_tree_error():
    # Syntax error
    p = Path("invalid.py")
    with patch("builtins.open", MagicMock(side_effect=SyntaxError())):
        assert parse_ast_tree(p) is None


def test_extract_regex_group():
    match = re.search(r"(\d+)-(\w+)", "123-abc")
    assert extract_regex_group(match, 1) == "123"
    assert extract_regex_group(match, 2) == "abc"
    assert extract_regex_group(None, 1) is None


def test_extract_method_name():
    assert extract_method_name_from_full_name("pkg::Class.method") == "method"
    assert (
        extract_method_name_from_full_name("pkg::func") == "pkg::func"
    )  # Wait, rsplit(".", 1) on "pkg::func" returns ["pkg::func"]
    # If there is no dot, it returns the whole thing.
