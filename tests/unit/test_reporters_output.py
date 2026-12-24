"""Reporter tests that assert on the text a user would actually see."""

import json
from io import StringIO

import pytest
from rich.console import Console

from pytest_coverage_impact.gateways.reporters import JSONReporter, TerminalReporter


def make_reporter():
    """Return a reporter and a function that reads everything it printed."""
    buffer = StringIO()
    console = Console(file=buffer, width=200, force_terminal=False, color_system=None)
    return TerminalReporter(console), buffer.getvalue


def item(name="pkg/mod.py::fn", **overrides):
    entry = {
        "function": name,
        "file": "pkg/mod.py",
        "impact": 4,
        "impact_score": 4.0,
        "coverage_percentage": 0.5,
        "complexity_score": 0.25,
    }
    entry.update(overrides)
    return entry


def test_timings_table_lists_steps_with_percentages_and_total():
    reporter, output = make_reporter()
    reporter.print_timings({"total": 4.0, "build_call_graph": 1.0, "estimate_complexity": 3.0})
    text = output()
    assert "Performance Summary" in text
    assert "Build Call Graph" in text and "1.00s" in text and "25.0%" in text
    assert "Estimate Complexity" in text and "3.00s" in text and "75.0%" in text
    assert "TOTAL" in text and "4.00s" in text


def test_timings_skip_steps_that_took_no_time():
    reporter, output = make_reporter()
    reporter.print_timings({"total": 1.0, "build_call_graph": 1.0, "load_coverage_data": 0})
    assert "Load Coverage Data" not in output()


@pytest.mark.parametrize("timings", [{}, {"build_call_graph": 1.0}, {"total": 0}])
def test_timings_without_a_total_print_nothing(timings):
    reporter, output = make_reporter()
    reporter.print_timings(timings)
    assert output() == ""


def test_summary_shows_totals():
    reporter, output = make_reporter()
    reporter.generate_report(
        [], totals={"num_statements": 10, "covered_lines": 7, "missing_lines": 3, "percent_covered": 70.0}
    )
    text = output()
    assert "Overall Coverage Summary" in text
    assert "70.0%" in text
    assert "No functions found for analysis" in text


def test_package_summary_groups_files_and_skips_empty_packages():
    reporter, output = make_reporter()
    files = {
        "alpha/a.py": {"summary": {"num_statements": 10, "covered_lines": 5}},
        "alpha/b.py": {"summary": {"num_statements": 10, "covered_lines": 10}},
        "packages/beta/c.py": {"summary": {"num_statements": 4, "covered_lines": 1}},
        "empty/d.py": {"summary": {"num_statements": 0, "covered_lines": 0}},
        "nosummary/e.py": {},
    }
    reporter.generate_report([], files=files)
    text = output()
    assert "alpha" in text and "75.0%" in text and "15/20" in text
    assert "beta" in text and "25.0%" in text and "1/4" in text
    assert "empty" not in text
    assert "nosummary" not in text
    assert "packages" not in text


def test_impact_table_honours_top_n_and_reports_totals():
    reporter, output = make_reporter()
    scores = [item(f"pkg/mod.py::f{i}", priority=10 - i) for i in range(5)]
    reporter.generate_report(scores, top_n=2)
    text = output()
    assert "f0" in text and "f1" in text
    assert "f2" not in text
    assert "Showing top 2 of 5 functions" in text


def test_long_names_are_truncated():
    reporter, output = make_reporter()
    long_file = "very/deep/" * 6 + "module.py"
    long_func = "pkg/mod.py::" + "x" * 40
    reporter.generate_report([item(long_func, file=long_file)])
    text = output()
    assert "..." + long_file[-32:] in text
    assert "x" * 22 + "..." in text
    assert "x" * 23 not in text


def test_confidence_below_one_is_shown_as_an_interval():
    reporter, output = make_reporter()
    reporter.generate_report([item(confidence=0.75), item("pkg/mod.py::sure", confidence=1.0)])
    text = output()
    assert "0.25 [±0.25]" in text
    assert text.count("[±") == 1


def test_fully_uncovered_function_shows_zero_percent_not_na():
    reporter, output = make_reporter()
    reporter.generate_report([item(coverage_percentage=0.0)])
    text = output()
    assert "0.0%" in text
    assert "N/A" not in text


def test_missing_coverage_percentage_shows_na():
    reporter, output = make_reporter()
    entry = item()
    del entry["coverage_percentage"]
    reporter.generate_report([entry])
    assert "N/A" in output()


def test_unmeasured_function_shows_na_and_measured_zero_shows_zero():
    reporter, output = make_reporter()
    reporter.generate_report([item("a.py::unknown", coverage_percentage=None), item("a.py::zero", coverage_percentage=0.0)])
    rows = {line for line in output().splitlines() if "unknown" in line or "zero" in line}
    assert any("N/A" in line for line in rows if "unknown" in line)
    assert any("0.0%" in line for line in rows if "zero" in line)


def test_coverage_column_is_labelled_as_file_level():
    reporter, output = make_reporter()
    reporter.generate_report([item()])
    assert "File Cov" in output()


def test_json_reporter_round_trips_through_a_file(tmp_path):
    out = tmp_path / "report.json"
    scores = [item("a.py::one"), item("a.py::two")]
    JSONReporter.generate_report(scores, out)
    data = json.loads(out.read_text())
    assert data["version"] == "1.0"
    assert data["total_functions"] == 2
    assert [f["function"] for f in data["functions"]] == ["a.py::one", "a.py::two"]


def test_json_reporter_into_a_missing_directory_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        JSONReporter.generate_report([item()], tmp_path / "no" / "such" / "dir" / "r.json")
