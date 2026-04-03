import ast

from pytest_coverage_impact.ml.feature_extractor import FeatureExtractor


def test_feature_extractor_coverage_extensions():
    code = """
def test_func(x, y=1, *args, **kwargs):
    x = 1
    x += 1
    x: int = 1
    if x > 1:
        return
    elif x < 0:
        pass
    else:
        del x

    for i in range(10):
        if i == 5:
            break
        elif i == 6:
            continue

    while x > 0:
        try:
            raise ValueError
        except ValueError:
            assert True
"""
    tree = ast.parse(code)
    func_node = tree.body[0]

    # Test count_statements with all node types
    count = FeatureExtractor.count_statements(func_node)
    assert count > 0

    # Test count_branches with else/elif
    branches = FeatureExtractor.count_branches(func_node)
    assert branches == 6.0

    # Test count_loops
    loops = FeatureExtractor.count_loops(func_node)
    assert loops == 2  # for, while

    # Test cyclomatic complexity components
    cyc = FeatureExtractor.cyclomatic_complexity(func_node)
    assert cyc > 1

    # Test count_exceptions
    excs = FeatureExtractor.count_exceptions(func_node)
    assert excs == 1


def test_feature_extractor_is_method():
    code = """
class MyClass:
    def method(self):
        pass

def func():
    pass
"""
    tree = ast.parse(code)
    class_def = tree.body[0]
    method = class_def.body[0]
    func = tree.body[1]

    assert FeatureExtractor.is_method(method, tree) == 1.0
    assert FeatureExtractor.is_method(func, tree) == 0.0
    assert FeatureExtractor.is_method(method, None) == 0.0


def test_feature_extractor_network_keywords():
    code = """
def net():
    urllib.request.urlopen("http://example.com")
    post("url")
    obj.get("url")
"""
    func_node = ast.parse(code).body[0]
    assert FeatureExtractor.detect_network_usage(func_node) == 1.0


def test_feature_extractor_snowflake_keywords():
    code = """
def snow():
    session.sql("SELECT 1")
    snowpark.Session()
    obj.snowflake_func()
"""
    func_node = ast.parse(code).body[0]
    assert FeatureExtractor.detect_snowflake_usage(func_node) == 1.0


def test_feature_extractor_filesystem_keywords():
    code = """
def fs():
    f = open("file")
    Path("file").read_text()
    f.write("text")
"""
    func_node = ast.parse(code).body[0]
    assert FeatureExtractor.detect_filesystem_usage(func_node) == 1.0


def test_feature_extractor_async():
    code = """
async def f():
    async for i in range(5):
        pass
"""
    tree = ast.parse(code)
    func_node = tree.body[0]
    features = FeatureExtractor.extract_features(func_node)
    assert features["is_async"]
    assert features["num_loops"] == 1
    assert FeatureExtractor.cyclomatic_complexity(func_node) > 1


def test_feature_extractor_bool_ops():
    code = """
def f(x, y):
    if x and y:
        pass
    if x or y:
        pass
"""
    func = ast.parse(code).body[0]
    # 1 base + 2 ifs + 2 boolops
    # Wait, cyclomatic complexity counts And/Or
    assert FeatureExtractor.cyclomatic_complexity(func) >= 3
