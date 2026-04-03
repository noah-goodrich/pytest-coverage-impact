# Weighted Composite Priority + Coverage-Weighted Reach

## Overview

The priority and impact logic was updated to:

1. **Weighted composite score (0–100)** – Replaced the additive coverage-urgency boost with a tiered weighted composite so scores are bounded and coverage does not drown impact.
2. **Coverage-weighted reach** – Impact (reach) is now weighted by caller coverage: callers with low coverage contribute more to a function’s impact than well-tested callers.

## Key Changes

### 1. Prioritizer: Weighted Composite (0–100)

**File**: `pytest_coverage_impact/core/prioritizer.py`

- **Removed**: `calculate_coverage_urgency_multiplier()` and the old additive-urgency logic.
- **Added**: `_get_coverage_weights(coverage_pct)` – returns `(w_cov, w_imp, w_ease)` by coverage tier.
- **Updated**: `calculate_priority(impact_score, complexity_score, coverage_pct, confidence=1.0)` – single formula, output always in [0, 100].

Signals (all normalized 0–100):

- `coverage_gap_score = (1 - coverage_pct) * 100`
- `impact_score` – already normalized by `prioritize_functions()`
- `ease_score = (1 - complexity_score) * 100`

Coverage tier weights:

| Coverage   | w_cov | w_imp | w_ease |
|-----------|-------|-------|--------|
| &lt;50%    | 0.60  | 0.30  | 0.10   |
| 50–70%    | 0.40  | 0.40  | 0.20   |
| 70–85%    | 0.20  | 0.50  | 0.30   |
| 85–90%    | 0.10  | 0.50  | 0.40   |
| 90%+      | 0.00  | 0.50  | 0.50   |

Formula: `score = w_cov * coverage_gap_score + w_imp * impact_score + w_ease * ease_score`, then clamped to [0, 100] and scaled by confidence.

### 2. Call Graph: Coverage-Weighted Impact

**File**: `pytest_coverage_impact/gateways/call_graph.py`

- **Added**: `calculate_all_impacts_weighted(file_coverage_pct: dict[str, float]) -> dict[str, float]`.
- Caller weight = `1 - file_coverage_pct.get(caller_file, 0.0)`.
- Impact formula: `impact(func) = sum(caller_weight + caller_weight * impact(caller) for caller in callers)`.

So functions called mainly by poorly tested code get higher impact than those called by well-tested code.

### 3. Impact Calculator

**File**: `pytest_coverage_impact/core/impact_calculator.py`

- Builds `file_coverage_pct` from coverage data and call graph files.
- `calculate_impact_scores()` now uses `calculate_all_impacts_weighted(file_coverage_pct)`; impact values are floats.

### 4. Simulation

**File**: `simulate_priority_weights.py`

- Uses the new weighted composite (0–100) and `Prioritizer.prioritize_functions()`.
- Checks: scores in [0, 100], top-20 not monopolized by low coverage, high-impact at moderate coverage can appear in top 10.

Run: `python simulate_priority_weights.py`

### 5. Tests

- **test_prioritizer.py**: New API (no `effort_multiplier`), weight-tier tests, score bounds, impact still matters at &lt;50%, zero coverage weight at 90%+.
- **test_impact_calculator.py**: Coverage-weighted impact higher for low-coverage callers; well-covered callers yield lower impact.
- **test_call_graph.py**: `calculate_all_impacts_weighted()` with caller coverage weights.
- Mocks updated to use `calculate_all_impacts_weighted` where the calculator is tested.

## Backward Compatibility

- **Breaking**: `calculate_priority()` now takes `(impact_score, complexity_score, coverage_pct, confidence=1.0)` and returns a float in [0, 100]. No `effort_multiplier`.
- Impact values from the calculator are now floats (coverage-weighted); consumers that assumed integers may need to adapt.

## Verification

- Reinstall: `pip install .` from pytest-coverage-impact.
- Full suite: `pytest tests/` (385 tests).
- Against excelsior-architect: `make test-all`; priority table shows scores in 0–100 and new rankings.
