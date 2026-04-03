import ast
from unittest.mock import MagicMock

from pytest_coverage_impact.gateways.call_graph import CallGraphVisitor, FunctionVisitor, find_python_files


def test_find_python_files_edge_cases(tmp_path):
    (tmp_path / "valid.py").touch()
    (tmp_path / "test").mkdir()
    (tmp_path / "test/ignored.py").touch()

    files = find_python_files(tmp_path)
    names = [f.name for f in files]

    assert "valid.py" in names
    assert "ignored.py" not in names


def test_function_visitor_empty_checks():
    # Test _is_empty_function via FunctionVisitor
    cg = MagicMock()
    visitor = FunctionVisitor(cg, "test.py")

    # Empty with pass
    node = ast.FunctionDef(
        name="func",
        args=ast.arguments(args=[], vararg=None, kwarg=None, defaults=[]),
        body=[ast.Pass()],
        decorator_list=[],
    )
    assert visitor._is_empty_function(node)

    # Empty with docstring
    node.body = [ast.Expr(value=ast.Constant(value="doc"))]
    assert visitor._is_empty_function(node)

    # NotImplementedError raise
    node.body = [ast.Raise(exc=ast.Name(id="NotImplementedError", ctx=ast.Load()))]
    assert visitor._is_empty_function(node)

    # Not empty
    node.body = [ast.Expr(value=ast.Constant(value="doc")), ast.Return(value=ast.Constant(value=1))]
    assert not visitor._is_empty_function(node)


def test_call_graph_visitor_extract_calls():
    visitor = CallGraphVisitor()

    # Test direct call: func()
    node = ast.Call(func=ast.Name(id="func", ctx=ast.Load()), args=[], keywords=[])
    visitor.visit(node)
    assert "func" in visitor.calls

    # Test method call: obj.method()
    node = ast.Call(
        func=ast.Attribute(value=ast.Name(id="obj", ctx=ast.Load()), attr="method", ctx=ast.Load()),
        args=[],
        keywords=[],
    )
    visitor.visit(node)
    assert "obj.method" in visitor.calls

    # Test nested: obj.attr.method()
    # obj.attr is Attribute(value=Name(obj), attr='attr')
    nested_attr = ast.Attribute(value=ast.Name(id="obj", ctx=ast.Load()), attr="attr", ctx=ast.Load())
    node = ast.Call(func=ast.Attribute(value=nested_attr, attr="method", ctx=ast.Load()), args=[], keywords=[])
    visitor.visit(node)
    assert "obj.attr.method" in visitor.calls


def test_find_python_files_custom_excludes(tmp_path):
    (tmp_path / "custom.py").touch()
    (tmp_path / "normal.py").touch()

    # Correct usage: exclude pattern matches part
    files = find_python_files(tmp_path, exclude_patterns=["custom.py"])
    names = [f.name for f in files]
    assert "normal.py" in names
    assert "custom.py" not in names
