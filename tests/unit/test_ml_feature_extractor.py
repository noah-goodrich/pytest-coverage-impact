import ast

from pytest_coverage_impact.ml.feature_extractor import FeatureExtractor


def test_feature_extractor_variations():
    code = """\
async def my_async_func(a, b, *args, **kwargs):
    if a > b:
        return a
    elif a < b:
        for i in range(10):
            if i % 2 == 0:
                print(i)
    else:
        try:
            open("file.txt")
        except Exception:
            pass
    return b
"""
    tree = ast.parse(code)
    func_node = tree.body[0]

    features = FeatureExtractor.extract_features(func_node, file_path="test.py")

    assert features["is_async"] == 1.0
    assert features["has_variadic_args"] == 1.0
    assert features["num_branches"] >= 2
    assert features["num_loops"] >= 1
    assert features["num_exceptions"] >= 1
    assert features["uses_filesystem"] == 1.0


def test_feature_extractor_is_method():
    code = "class MyClass:\n    def my_method(self):\n        pass\n"
    tree = ast.parse(code)
    class_node = tree.body[0]
    method_node = class_node.body[0]

    assert FeatureExtractor.is_method(method_node, tree) == 1.0
    assert FeatureExtractor.is_method(method_node, None) == 0.0


def test_feature_extractor_detect_network():
    code = "def f():\n    requests.get('url')\n"
    tree = ast.parse(code)
    func_node = tree.body[0]
    assert FeatureExtractor.detect_network_usage(func_node) == 1.0


def test_feature_extractor_detect_snowflake():
    code = "def f():\n    session.sql('SELECT 1')\n"
    tree = ast.parse(code)
    func_node = tree.body[0]
    assert FeatureExtractor.detect_snowflake_usage(func_node) == 1.0
