"""Call graph behaviour on real source trees written to a temporary directory."""

import ast

import pytest

from pytest_coverage_impact.gateways.call_graph import (
    CallGraph,
    CallGraphVisitor,
    build_call_graph,
    find_python_files,
)


def write_tree(root, files):
    """Write ``{relative_path: source}`` under root and return root."""
    for rel, source in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(source, bytes):
            path.write_bytes(source)
        else:
            path.write_text(source)
    return root


def defined(graph):
    """Names of functions that have a real definition (not just a call target)."""
    return {name for name, data in graph.graph.items() if data["file"]}


def test_plain_function_calls_link_to_their_definitions(tmp_path):
    write_tree(
        tmp_path,
        {
            "core.py": "def helper():\n    return 1\n\n\ndef user():\n    return helper()\n",
            "other.py": "from core import helper\n\n\ndef another():\n    return helper()\n",
        },
    )
    graph = build_call_graph(tmp_path)
    assert graph.graph["core.py::helper"]["called_by"] == {"core.py::user", "other.py::another"}
    assert graph.graph["core.py::user"]["calls"] == {"core.py::helper"}
    assert graph.calculate_all_impacts()["core.py::helper"] == 2


def test_bare_call_does_not_link_to_a_method_with_the_same_name(tmp_path):
    write_tree(
        tmp_path,
        {
            "box.py": "class Box:\n    def size(self):\n        return 1\n",
            "user.py": "from sizes import size\n\n\ndef user():\n    return size()\n",
        },
    )
    graph = build_call_graph(tmp_path)
    assert "box.py::Box.size" in defined(graph)
    assert graph.graph["box.py::Box.size"]["called_by"] == set()


def test_same_file_definition_wins_over_other_files(tmp_path):
    write_tree(
        tmp_path,
        {
            "a.py": "def run():\n    return 1\n\n\ndef caller():\n    return run()\n",
            "b.py": "def run():\n    return 2\n",
        },
    )
    graph = build_call_graph(tmp_path)
    assert graph.graph["a.py::caller"]["calls"] == {"a.py::run"}
    assert graph.graph["b.py::run"]["called_by"] == set()


def test_builtin_calls_do_not_become_functions(tmp_path):
    write_tree(tmp_path, {"m.py": "def show(items):\n    print(len(items))\n    return list(range(3))\n"})
    graph = build_call_graph(tmp_path)
    assert defined(graph) == {"m.py::show"}


def test_recursion_is_not_counted_as_an_outside_caller(tmp_path):
    write_tree(tmp_path, {"m.py": "def fact(n):\n    return 1 if n < 2 else n * fact(n - 1)\n"})
    graph = build_call_graph(tmp_path)
    assert graph.calculate_all_impacts()["m.py::fact"] == 0


def test_recursion_does_not_link_to_a_same_named_function_elsewhere(tmp_path):
    write_tree(
        tmp_path,
        {
            "a.py": "def walk(n):\n    return walk(n - 1) if n else 0\n",
            "b.py": "def walk(n):\n    return n\n",
        },
    )
    graph = build_call_graph(tmp_path)
    assert graph.graph["a.py::walk"]["calls"] == set()
    assert graph.graph["b.py::walk"]["called_by"] == set()


def test_mutual_recursion_terminates(tmp_path):
    write_tree(
        tmp_path,
        {"m.py": "def ping(n):\n    return pong(n)\n\n\ndef pong(n):\n    return ping(n)\n"},
    )
    impacts = build_call_graph(tmp_path).calculate_all_impacts()
    assert set(impacts) >= {"m.py::ping", "m.py::pong"}
    assert all(value >= 0 for value in impacts.values())


def test_async_functions_and_methods_are_part_of_the_graph(tmp_path):
    write_tree(
        tmp_path,
        {
            "svc.py": (
                "async def fetch(x):\n    return x + 1\n\n\n"
                "class Client:\n    async def get(self, x):\n        return await fetch(x)\n"
            )
        },
    )
    graph = build_call_graph(tmp_path)
    assert {"svc.py::fetch", "svc.py::Client.get"} <= defined(graph)
    assert graph.graph["svc.py::Client.get"]["is_method"] is True
    assert graph.graph["svc.py::fetch"]["called_by"] == {"svc.py::Client.get"}


def test_methods_get_class_names_and_dunders_and_stubs_are_skipped(tmp_path):
    write_tree(
        tmp_path,
        {
            "k.py": (
                "from abc import ABC\nfrom typing import Protocol\n\n\n"
                "class Real:\n    def __init__(self):\n        self.x = 1\n\n    def work(self):\n        return self.x\n\n"
                "    def todo(self):\n        raise NotImplementedError\n\n"
                "    def todo2(self):\n        raise NotImplementedError('later')\n\n"
                "    def doc(self):\n        '''only a docstring'''\n\n"
                "    def stub(self):\n        pass\n\n\n"
                "class Port(Protocol):\n    def method(self):\n        return 1\n\n\n"
                "class Base(ABC):\n    def method(self):\n        return 1\n"
            )
        },
    )
    graph = build_call_graph(tmp_path)
    assert defined(graph) == {"k.py::Real.work"}
    assert graph.graph["k.py::Real.work"]["class_name"] == "Real"


def test_only_true_dunders_are_skipped(tmp_path):
    source = "def __main__():\n    return 1\n\n\ndef __private():\n    return 1\n\n\ndef trailing__():\n    return 1\n"
    write_tree(tmp_path, {"d.py": source})
    assert defined(build_call_graph(tmp_path)) == {"d.py::__private", "d.py::trailing__"}


def test_method_calls_through_attribute_chains_resolve_to_definitions(tmp_path):
    write_tree(
        tmp_path,
        {
            "log.py": "class Logger:\n    def error(self, msg):\n        return msg\n",
            "app.py": (
                "def one(logger):\n    return logger.error('x')\n\n\n"
                "def two(self):\n    return self.logger.error('x')\n\n\n"
                "def three(self):\n    return self.a.b.error('x')\n"
            ),
        },
    )
    graph = build_call_graph(tmp_path)
    assert graph.graph["log.py::Logger.error"]["called_by"] == {"app.py::one", "app.py::two"}
    assert graph.graph["app.py::three"]["calls"] == {"self.a.b.error"}


def test_files_that_cannot_be_read_are_skipped_not_fatal(tmp_path):
    write_tree(
        tmp_path,
        {
            "good.py": "def fine():\n    return 1\n",
            "broken.py": "def broken(:\n",
            "binary.py": b"\xff\xfe\x00 not utf-8 \xff",
        },
    )
    assert defined(build_call_graph(tmp_path)) == {"good.py::fine"}


def test_tests_hidden_dirs_and_caches_are_excluded_by_default(tmp_path):
    write_tree(
        tmp_path,
        {
            "pkg/real.py": "def real():\n    return 1\n",
            "test/helper.py": "def in_test_dir():\n    return 1\n",
            "pkg/test_thing.py": "def in_test_file():\n    return 1\n",
            ".venv/lib.py": "def hidden():\n    return 1\n",
            "__pycache__/x.py": "def cached():\n    return 1\n",
        },
    )
    names = {p.name for p in find_python_files(tmp_path)}
    assert names == {"real.py"}


def test_custom_exclude_patterns_replace_the_defaults(tmp_path):
    write_tree(tmp_path, {"keep.py": "def keep():\n    return 1\n", "skipme/x.py": "def skip():\n    return 1\n"})
    names = {p.name for p in find_python_files(tmp_path, exclude_patterns=["skipme"])}
    assert names == {"keep.py"}


def test_package_prefix_limits_the_graph(tmp_path):
    write_tree(tmp_path, {"mine/a.py": "def a():\n    return 1\n", "theirs/b.py": "def b():\n    return 1\n"})
    assert defined(build_call_graph(tmp_path, package_prefix="mine")) == {"mine/a.py::a"}


class RecordingProgress:
    """Progress monitor double that records its calls."""

    def __init__(self):
        self.tasks = []
        self.updates = 0
        self.completed = []

    def add_task(self, description, total=None):
        self.tasks.append((description, total))
        return len(self.tasks)

    def update(self, task_id, advance=0, description=None):
        self.updates += 1

    def update_description(self, task_id, description):
        self.updates += 1

    def complete_task(self, task_id):
        self.completed.append(task_id)


def test_progress_is_reported_for_parsing_and_resolution(tmp_path):
    write_tree(
        tmp_path,
        {"a.py": "def a():\n    return 1\n", "b.py": "def b():\n    return 1\n", "bad.py": "def (:\n"},
    )
    progress = RecordingProgress()
    build_call_graph(tmp_path, progress_monitor=progress)
    descriptions = [d for d, _ in progress.tasks]
    assert "[green]Parsing files" in descriptions
    assert "[yellow]Resolving method calls" in descriptions
    assert progress.tasks[0][1] == 3
    assert len(progress.completed) == 2


def test_visitor_collects_each_call_shape():
    visitor = CallGraphVisitor()
    visitor.visit(ast.parse("f()\nobj.m()\nself.a.b.m()\nx().y()\nz[0]()"))
    assert visitor.calls == {"f", "obj.m", "self.a.b.m", "x"}


def test_resolving_with_no_methods_leaves_graph_unchanged():
    graph = CallGraph()
    graph.add_call("a", "b")
    graph.resolve_method_calls()
    assert graph.graph["a"]["calls"] == {"b"}


@pytest.mark.parametrize("missing", ["nothing_here", "also.missing"])
def test_get_impact_of_unknown_function_is_zero(missing):
    graph = CallGraph()
    graph.calculate_all_impacts()
    assert graph.get_impact(missing) == 0


def test_bare_call_to_a_builtin_is_not_linked_to_a_project_function_that_shadows_it(tmp_path):
    write_tree(
        tmp_path,
        {
            "store.py": "def open(path):\n    return path\n",
            "user.py": "def read(p):\n    return open(p)\n",
        },
    )
    graph = build_call_graph(tmp_path)
    assert graph.graph["store.py::open"]["called_by"] == set()
    assert graph.calculate_all_impacts()["store.py::open"] == 0


def test_names_imported_from_outside_the_project_are_not_linked(tmp_path):
    write_tree(
        tmp_path,
        {
            "a.py": "def run():\n    return 1\n",
            "b.py": "def run():\n    return 2\n",
            "c.py": "def run():\n    return 3\n",
            "user.py": "from subprocess import run\n\n\ndef go():\n    return run(['ls'])\n",
        },
    )
    graph = build_call_graph(tmp_path)
    for name in ("a.py::run", "b.py::run", "c.py::run"):
        assert graph.graph[name]["called_by"] == set()


def test_a_from_import_links_only_the_imported_definition(tmp_path):
    write_tree(
        tmp_path,
        {
            "a.py": "def run():\n    return 1\n",
            "b.py": "def run():\n    return 2\n",
            "user.py": "from b import run\n\n\ndef go():\n    return run()\n",
        },
    )
    graph = build_call_graph(tmp_path)
    assert graph.graph["user.py::go"]["calls"] == {"b.py::run"}
    assert graph.graph["a.py::run"]["called_by"] == set()


def test_aliased_and_relative_imports_resolve_to_the_definition(tmp_path):
    write_tree(
        tmp_path,
        {
            "pkg/__init__.py": "",
            "pkg/helpers.py": "def work():\n    return 1\n",
            "pkg/other.py": "def work():\n    return 2\n",
            "pkg/user.py": "from .helpers import work as w\n\n\ndef go():\n    return w()\n",
        },
    )
    graph = build_call_graph(tmp_path)
    assert graph.graph["pkg/user.py::go"]["calls"] == {"pkg/helpers.py::work"}
    assert graph.graph["pkg/other.py::work"]["called_by"] == set()


def test_a_name_re_exported_by_a_package_init_resolves_to_its_definition(tmp_path):
    write_tree(
        tmp_path,
        {
            "pkg/__init__.py": "from pkg.core import work\n",
            "pkg/core.py": "def work():\n    return 1\n",
            "user.py": "from pkg import work\n\n\ndef go():\n    return work()\n",
        },
    )
    graph = build_call_graph(tmp_path)
    assert graph.graph["user.py::go"]["calls"] == {"pkg/core.py::work"}


def test_a_source_layout_prefix_does_not_break_import_resolution(tmp_path):
    write_tree(
        tmp_path,
        {
            "src/app/__init__.py": "",
            "src/app/core.py": "def work():\n    return 1\n",
            "src/app/user.py": "from app.core import work\n\n\ndef go():\n    return work()\n",
        },
    )
    graph = build_call_graph(tmp_path)
    assert graph.graph["src/app/user.py::go"]["calls"] == {"src/app/core.py::work"}


def test_a_parameter_named_like_a_project_function_is_not_a_call_to_it(tmp_path):
    write_tree(
        tmp_path,
        {
            "util.py": "def run():\n    return 1\n",
            "user.py": "from util import run\n\n\ndef go(run):\n    return run()\n",
        },
    )
    graph = build_call_graph(tmp_path)
    assert graph.graph["util.py::run"]["called_by"] == set()


def test_a_function_local_import_does_not_override_the_module_level_binding(tmp_path):
    write_tree(
        tmp_path,
        {
            "a.py": "def work():\n    return 1\n",
            "b.py": "def work():\n    return 2\n",
            "user.py": (
                "from a import work\n\n\ndef first():\n    return work()\n\n\n"
                "def second():\n    from b import work\n    return work()\n"
            ),
        },
    )
    graph = build_call_graph(tmp_path)
    assert graph.graph["user.py::first"]["calls"] == {"a.py::work"}


def test_a_package_root_does_not_treat_library_imports_as_its_own_modules(tmp_path):
    write_tree(
        tmp_path,
        {
            "proj/__init__.py": "",
            "proj/logging.py": "def getLogger():\n    return 1\n",
            "proj/user.py": "from logging import getLogger\n\n\ndef go():\n    return getLogger()\n",
        },
    )
    graph = build_call_graph(tmp_path / "proj")
    assert graph.graph["logging.py::getLogger"]["called_by"] == set()


def test_imports_that_name_the_analysed_package_itself_resolve(tmp_path):
    write_tree(
        tmp_path,
        {
            "proj/core.py": "def work():\n    return 1\n",
            "proj/user.py": "from proj.core import work\n\n\ndef go():\n    return work()\n",
        },
    )
    graph = build_call_graph(tmp_path / "proj")
    assert graph.graph["user.py::go"]["calls"] == {"core.py::work"}


def test_a_library_import_does_not_link_to_a_same_named_module_inside_a_package(tmp_path):
    write_tree(
        tmp_path,
        {
            "pkg/__init__.py": "",
            "pkg/logging.py": "def getLogger():\n    return 1\n",
            "user.py": "from logging import getLogger\n\n\ndef go():\n    return getLogger()\n",
        },
    )
    graph = build_call_graph(tmp_path)
    assert graph.graph["pkg/logging.py::getLogger"]["called_by"] == set()
