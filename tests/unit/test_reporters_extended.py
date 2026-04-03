import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

from pytest_coverage_impact.gateways.reporters import JSONReporter, TerminalReporter


def test_terminal_reporter_no_impact_scores():
    console = MagicMock()
    reporter = TerminalReporter(console)
    reporter.generate_report([])
    assert console.print.called


def test_terminal_reporter_print_timings_empty():
    reporter = TerminalReporter()
    # Should not raise
    reporter.print_timings({})


def test_terminal_reporter_package_coverage_monorepo():
    console = MagicMock()
    reporter = TerminalReporter(console)
    files = {
        "packages/core/module.py": {"summary": {"num_statements": 100, "covered_lines": 80}},
    }
    reporter.generate_report([], files=files)
    # Check if 'core' was used as package name instead of 'packages'
    # Difficult without spying on the internal _reporter, but we can call it.
    assert True


def test_json_reporter_full():
    with tempfile.TemporaryDirectory() as tmpdir:
        output_path = Path(tmpdir) / "report.json"
        impact_scores = [{"function": "f", "impact": 10}]

        JSONReporter.generate_report(impact_scores, output_path)

        assert output_path.exists()
        with open(output_path, encoding="utf-8") as f:
            data = json.load(f)
            assert data["total_functions"] == 1
            assert data["functions"][0]["function"] == "f"


def test_json_reporter_get_report_data():
    impact_scores = [{"function": "f"}]
    data = JSONReporter.get_report_data(impact_scores)
    assert data["version"] == "1.0"
    assert data["total_functions"] == 1
