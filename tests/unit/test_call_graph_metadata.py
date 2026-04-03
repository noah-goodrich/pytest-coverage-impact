from pytest_coverage_impact.gateways.call_graph import CallGraph, FunctionMetadata


def test_function_metadata():
    m = FunctionMetadata(
        full_name="pkg.module::Class.method", file_path="pkg/module.py", line=10, is_method=True, class_name="Class"
    )
    assert m.full_name == "pkg.module::Class.method"
    assert m.is_method is True


def test_call_graph_init():
    cg = CallGraph()
    assert cg.graph is not None
    assert cg._impact_cache == {}


def test_call_graph_add_function():
    cg = CallGraph()
    m = FunctionMetadata("f", "f.py", 1)
    cg.add_function(m)
    assert cg.graph["f"]["file"] == "f.py"


def test_call_graph_resolve_method_nested():
    cg = CallGraph()
    class_methods = {"Logger.error": ["logger.py::Logger.error"]}
    # self.logger.error -> parts=["self", "logger", "error"] -> len=3
    add, rem = cg._resolve_method_call("self.logger.error", class_methods)
    assert "logger.py::Logger.error" in add
    assert "self.logger.error" in rem
