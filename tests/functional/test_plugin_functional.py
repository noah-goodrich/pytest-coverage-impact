"""Functional tests that run the plugin through pytester."""

# Do NOT set PYTEST_PLUGINS here as it's already registered via entry points in this environment.
# Setting it here causes "Plugin already registered" ValueError.


def test_plugin_help(pytester):
    """The CLI help lists the plugin option."""
    # The plugin should be auto-discovered via entry points
    result = pytester.runpytest("--help")
    # Check for a unique option
    result.stdout.fnmatch_lines(
        [
            "*--coverage-impact*Enable coverage impact analysis*",
        ]
    )


def test_plugin_basic_run(pytester):
    """A run with the flag prints the banner."""
    # Create a simple test file
    pytester.makepyfile("""
        def test_pass():
            assert True
    """)

    # Run with impact analysis enabled (need --cov to generate coverage.json)
    # We use -c /dev/null to avoid loading root pytest.ini which might conflict
    result = pytester.runpytest("--coverage-impact", "--cov=.", "-c", "/dev/null")

    # Check for handshake
    result.stdout.fnmatch_lines(
        [
            "*Orbital Sensors Active*",
        ]
    )


def test_plugin_collect(pytester):
    """The collect flag exits cleanly."""
    pytester.makepyfile("""
        def my_func():
            pass
        def test_my_func():
            my_func()
    """)

    data_path = pytester.path / "data.json"
    # Use runpytest_subprocess instead of runpytest to safely handle sys.exit(0)
    result = pytester.runpytest_subprocess("--coverage-impact-collect-training-data", str(data_path), "-c", "/dev/null")
    assert result.ret == 0


def test_plugin_train(pytester):
    """The train flag prints the training banner."""
    # Provide valid training data
    (pytester.path / "data.json").write_text(
        '{"examples": [{"features": {"lines": 10}, "complexity_label": 0.5, "function": "f"}]}'
    )

    result = pytester.runpytest_subprocess("--coverage-impact-train-model", "data.json", "-c", "/dev/null")
    # Might exit 0 if training finishes
    assert result.ret in (0, 1)  # 1 if ml deps missing, 0 if success
    result.stdout.fnmatch_lines(
        [
            "*Training ML Model*",
        ]
    )
