import ast
import textwrap

from pytest_coverage_impact.gateways.call_graph import CallGraph, CallGraphVisitor, FunctionVisitor


def test_call_graph_visitor_direct_calls():
    visitor = CallGraphVisitor()
    code = "func1(); func2()"
    tree = ast.parse(code)
    visitor.visit(tree)
    assert "func1" in visitor.calls
    assert "func2" in visitor.calls


def test_call_graph_visitor_attribute_calls():
    visitor = CallGraphVisitor()
    code = "obj.method(); a.b.c.nested_method()"
    tree = ast.parse(code)
    visitor.visit(tree)
    assert "obj.method" in visitor.calls
    assert "a.b.c.nested_method" in visitor.calls


def test_visitor_complex_nesting():
    cg = CallGraph()
    visitor = FunctionVisitor(cg, "test.py")

    code = textwrap.dedent("""
        class Outer:
            def method_one(self):
                self.inner = self.Inner()
                self.inner.do_nested()
                return 1

            class Inner:
                def do_nested(self):
                    return 2

        def top_level():
            o = Outer()
            o.method_one()
    """)
    tree = ast.parse(code)
    visitor.visit(tree)

    # Formats: file.py::Class.method or file.py::function
    assert "test.py::Outer.method_one" in cg.graph
    assert "test.py::Inner.do_nested" in cg.graph
    assert "test.py::top_level" in cg.graph


def test_visitor_interface_detection():
    cg = CallGraph()
    visitor = FunctionVisitor(cg, "test.py")

    code = textwrap.dedent("""
        from typing import Protocol
        import abc

        class MyProtocol(Protocol):
            def req(self): ...

        class MyABC(abc.ABC):
            @abc.abstractmethod
            def abs_req(self): pass
    """)
    tree = ast.parse(code)
    visitor.visit(tree)

    # Interface methods should NOT be in cg.graph because they are filtered out
    # but their classes might be tracked in internal class mappings if any.
    # Actually FunctionVisitor.visit_FunctionDef has:
    # if self.is_interface_class or self._is_empty_function(node): return
    assert "test.py::MyProtocol.req" not in cg.graph
    assert "test.py::MyABC.abs_req" not in cg.graph


def test_is_empty_function_scenarios():
    cg = CallGraph()
    visitor = FunctionVisitor(cg, "test.py")

    code = textwrap.dedent("""
        def empty1():
            pass
        def empty2():
            '''docstring'''
            ...
        def not_empty():
            return 1
    """)
    tree = ast.parse(code)
    visitor.visit(tree)

    assert "test.py::empty1" not in cg.graph
    assert "test.py::empty2" not in cg.graph
    assert "test.py::not_empty" in cg.graph
