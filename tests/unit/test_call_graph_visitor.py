import ast

from pytest_coverage_impact.gateways.call_graph import CallGraph, CallGraphVisitor, FunctionVisitor


def test_get_attribute_chain():
    visitor = CallGraphVisitor()
    code = "def snippet():\n    obj.attr.subattr.method()\n"
    tree = ast.parse(code)
    visitor.visit(tree)
    assert "obj.attr.subattr.method" in visitor.calls


def test_check_if_interface_protocol():
    visitor = FunctionVisitor(None, "test.py")
    code = "from typing import Protocol\nclass MyProto(Protocol):\n    pass\n"
    tree = ast.parse(code)
    node = tree.body[1]
    assert visitor._check_if_interface(node) is True


def test_check_if_interface_abc():
    visitor = FunctionVisitor(None, "test.py")
    code = "from abc import ABC\nclass MyABC(ABC):\n    pass\n"
    tree = ast.parse(code)
    node = tree.body[1]
    assert visitor._check_if_interface(node) is True


def test_is_empty_function_variations():
    visitor = FunctionVisitor(None, "test.py")
    snippets = [
        'def f1():\n    """doc"""\n    ...\n',
        "def f2():\n    pass\n",
        "def f3():\n    raise NotImplementedError\n",
        "def f4():\n    raise NotImplementedError('msg')\n",
    ]
    for snippet in snippets:
        tree = ast.parse(snippet)
        assert visitor._is_empty_function(tree.body[0]) is True


def test_visit_function_def_dunder():
    cg = CallGraph()
    visitor = FunctionVisitor(cg, "test.py")
    code = "def __init__(self):\n    pass\n"
    tree = ast.parse(code)
    visitor.visit(tree)
    assert len(cg.graph) == 0
