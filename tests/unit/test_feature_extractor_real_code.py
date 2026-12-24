"""FeatureExtractor on real parsed source snippets."""

import ast
import textwrap

import pytest

from pytest_coverage_impact.ml.feature_extractor import FeatureExtractor


def parse(source):
    """Return (module_tree, first function node) for dedented source."""
    tree = ast.parse(textwrap.dedent(source))
    func = next(n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))
    return tree, func


@pytest.mark.parametrize(
    ("body", "fs", "net", "snow"),
    [
        ("open('x')", 1.0, 0.0, 0.0),
        ("p.write(data)", 1.0, 0.0, 0.0),
        ("Path('x')", 1.0, 0.0, 0.0),
        ("requests.post(url)", 0.0, 1.0, 0.0),
        ("urlopen(url)", 0.0, 1.0, 0.0),
        ("do_fetch(url)", 0.0, 1.0, 0.0),
        ("conn.snowflake_cursor()", 0.0, 0.0, 1.0),
        ("session.sql('select 1')", 0.0, 0.0, 1.0),
        ("build_snowpark_session()", 0.0, 0.0, 1.0),
        ("a.b.c(1)", 0.0, 0.0, 0.0),
        ("x = 1 + 2", 0.0, 0.0, 0.0),
    ],
)
def test_external_interaction_detection(body, fs, net, snow):
    _, func = parse(f"def f(session=None):\n    {body}\n")
    assert FeatureExtractor.detect_filesystem_usage(func) == fs
    assert FeatureExtractor.detect_network_usage(func) == net
    assert FeatureExtractor.detect_snowflake_usage(func) == snow


def test_features_without_a_file_path_never_report_external_use():
    tree, func = parse("def f():\n    open('x')\n    requests.get('u')\n")
    features = FeatureExtractor.extract_features(func, tree)
    assert features["uses_filesystem"] == features["uses_network"] == features["uses_snowflake"] == 0.0
    features = FeatureExtractor.extract_features(func, tree, "mod.py")
    assert features["uses_filesystem"] == features["uses_network"] == 1.0


def test_call_extraction_records_names_and_simple_attribute_calls_only():
    _, func = parse("def f(o):\n    a()\n    o.b()\n    o.c.d()\n    e()()\n")
    assert FeatureExtractor.extract_function_calls(func) == ["a", "o.b", "e"]


def test_unique_calls_are_counted_separately_from_total_calls():
    tree, func = parse("def f():\n    a()\n    a()\n    b()\n")
    features = FeatureExtractor.extract_features(func, tree)
    assert features["num_function_calls"] == 3
    assert features["num_unique_calls"] == 2


def test_method_membership_comes_from_the_module_tree():
    tree, _ = parse("class K:\n    def m(self):\n        return 1\n\n\ndef free():\n    return 2\n")
    method = tree.body[0].body[0]
    free = tree.body[1]
    assert FeatureExtractor.is_method(method, tree) == 1.0
    assert FeatureExtractor.is_method(free, tree) == 0.0
    assert FeatureExtractor.is_method(method, None) == 0.0


def test_async_and_variadic_flags():
    tree, func = parse("async def f(a, *args, **kw):\n    return a\n")
    features = FeatureExtractor.extract_features(func, tree)
    assert features["is_async"] is True
    assert features["has_variadic_args"] is True
    assert features["num_parameters"] == 1


def test_control_flow_counts_on_real_code():
    _, func = parse(
        """
        def f(items):
            total = 0
            for i in items:
                if i > 0 and i < 10:
                    total += i
                elif i == 0:
                    continue
                else:
                    total -= 1
            while total > 100:
                total -= 1
            try:
                return total
            except ValueError:
                return -1
        """
    )
    assert FeatureExtractor.count_loops(func) == 2.0
    assert FeatureExtractor.count_exceptions(func) == 1.0
    assert FeatureExtractor.count_returns(func) == 2.0
    assert FeatureExtractor.cyclomatic_complexity(func) == 1 + 2 + 1 + 1 + 1 + 1
    assert FeatureExtractor.count_branches(func) >= 2.0
