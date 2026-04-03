import ast

from pytest_coverage_impact.gateways.call_graph import CallGraph, FunctionMetadata, FunctionVisitor, find_python_files


def test_call_graph_cycle_detection():
    cg = CallGraph()
    # A -> B -> A
    cg.add_call("A", "B")
    cg.add_call("B", "A")
    cg.graph["A"]["called_by"].add("B")
    cg.graph["B"]["called_by"].add("A")

    impacts = cg.calculate_all_impacts()
    # In a simple A <-> B cycle, impact calculation should not infinite loop
    # Impact(A) = 1 (direct B) + compute_impact(B)
    # compute_impact(B) = 1 (direct A) + compute_impact(A) -> cycle -> 0
    # So Impact(A) = 1 + 1 = 2? Wait, the implementation returns 0 on cycle visit.
    # Current implementation:
    # compute_impact(A):
    #   visited={A}
    #   direct=1 (B)
    #   indirect = compute_impact(B)
    #     visited={A, B}
    #     direct=1 (A)
    #     indirect = compute_impact(A) -> cycle -> 0
    #     total(B) = 1 + 0 = 1
    #   total(A) = 1 + 1 = 2
    assert impacts["A"] >= 1


def test_function_visitor_empty_functions():
    cg = CallGraph()
    file_path = "test.py"
    visitor = FunctionVisitor(cg, file_path)

    code = """
def normal_func():
    print("hello")

def empty_pass():
    pass

def empty_doc():
    \"\"\"Docstring only\"\"\"

def empty_ellipsis():
    ...

def empty_not_implemented():
    raise NotImplementedError()

class MyInterface:
    def method(self):
        pass
"""
    tree = ast.parse(code)
    visitor.visit(tree)

    # normal_func should be in cg, plus 'print' which it calls
    assert "test.py::normal_func" in cg.graph
    # Ensure none of the empty functions are in cg
    for name in ["empty_pass", "empty_doc", "empty_ellipsis", "empty_not_implemented", "method"]:
        assert not any(name in key for key in cg.graph.keys() if "test.py" in key)


def test_resolve_method_calls_complex():
    cg = CallGraph()
    # Caller calls "obj.method"
    cg.graph["caller"]["calls"].add("obj.method")

    # Add potential matches
    cg.add_function(FunctionMetadata("file1.py::ClassA.method", "file1.py", 1, True, "ClassA"))
    cg.add_function(FunctionMetadata("file2.py::ClassB.method", "file2.py", 1, True, "ClassB"))

    cg.resolve_method_calls()

    calls = cg.graph["caller"]["calls"]
    assert "file1.py::ClassA.method" in calls
    assert "file2.py::ClassB.method" in calls
    assert "obj.method" not in calls


def test_find_python_files_exclude(tmp_path):
    # Create some files
    d = tmp_path / "sub"
    d.mkdir()
    (d / "a.py").write_text("pass")
    (tmp_path / "b.py").write_text("pass")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "c.py").write_text("pass")

    files = find_python_files(tmp_path, exclude_patterns=["__pycache__"])
    assert len(files) == 2
    assert any("a.py" in str(f) for f in files)
    assert any("b.py" in str(f) for f in files)
    assert not any("c.py" in str(f) for f in files)
