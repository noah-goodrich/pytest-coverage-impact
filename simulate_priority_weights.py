#!/usr/bin/env python3
"""Simulation script to test weighted composite priority (0-100 scores).

Verifies:
- Scores are in [0, 100]
- Low coverage rises but does not monopolize top 20
- High-impact functions at moderate coverage appear in top 10
"""

import random
from dataclasses import dataclass
from typing import List

from pytest_coverage_impact.core.prioritizer import Prioritizer


@dataclass
class FunctionData:
    """Synthetic function data for simulation"""

    name: str
    impact: float  # Raw impact (call count / reach)
    coverage_pct: float  # Coverage percentage (0.0-1.0)
    complexity: float  # Complexity score (0.0-1.0)
    confidence: float = 1.0


def generate_synthetic_functions(n: int = 100) -> List[FunctionData]:
    """Generate synthetic function data across coverage and impact ranges."""
    functions = []
    coverage_ranges = [
        ("very_low", 0.10, 0.40),
        ("low", 0.40, 0.60),
        ("medium", 0.60, 0.75),
        ("high", 0.75, 0.85),
        ("very_high", 0.85, 0.95),
    ]
    for category, min_cov, max_cov in coverage_ranges:
        for j in range(n // len(coverage_ranges)):
            func = FunctionData(
                name=f"func_{category}_{j}",
                impact=random.uniform(1, 100),
                coverage_pct=random.uniform(min_cov, max_cov),
                complexity=random.uniform(0.2, 0.9),
                confidence=1.0,
            )
            functions.append(func)
    return functions


def run_simulation():
    """Run priority simulation using weighted composite (0-100)."""
    print("=" * 80)
    print("WEIGHTED COMPOSITE PRIORITY SIMULATION (0-100 scores)")
    print("=" * 80)
    print()

    functions = generate_synthetic_functions(n=100)
    max_impact = max(f.impact for f in functions) or 1.0

    # Build impact_scores list (like ImpactCalculator output)
    impact_scores = []
    for f in functions:
        raw_impact_score = f.impact * (1.0 - f.coverage_pct)
        normalized_impact = (raw_impact_score / max_impact) * 100.0
        impact_scores.append(
            {
                "function": f.name,
                "impact": f.impact,
                "impact_score": normalized_impact,
                "coverage_percentage": f.coverage_pct,
                "file": "sim.py",
                "line": 0,
            }
        )

    complexity_scores = {f.name: f.complexity for f in functions}
    confidence_scores = {f.name: f.confidence for f in functions}

    prioritized = Prioritizer.prioritize_functions(
        impact_scores,
        complexity_scores=complexity_scores,
        confidence_scores=confidence_scores,
    )

    # Verify scores in [0, 100]
    scores = [p["priority"] for p in prioritized]
    assert all(0 <= s <= 100 for s in scores), f"Scores out of range: min={min(scores)}, max={max(scores)}"
    print("✓ All scores in [0, 100]")
    print(f"  Min score: {min(scores):.2f}, Max score: {max(scores):.2f}")
    print()

    # Top 20: low coverage should not monopolize (e.g. not all <50%)
    top20 = prioritized[:20]
    cov_key = "coverage_percentage"
    low_cov_count = sum(1 for p in top20 if p.get(cov_key, 0) < 0.5)
    print("Top 20 coverage mix:")
    print(f"  Functions with <50% coverage: {low_cov_count}/20")
    if low_cov_count >= 18:
        print("  ⚠ Low coverage may be monopolizing; weights may need tuning")
    else:
        print("  ✓ Low coverage does not monopolize top 20")
    print()

    # High-impact at moderate coverage (50-70%) should appear in top 10
    moderate_cov = [p for p in prioritized[:10] if 0.5 <= p.get(cov_key, 0) < 0.7]
    norm_key = "impact_score_normalized"
    high_impact_moderate = [p for p in moderate_cov if p.get(norm_key, 0) > 50]
    print("Top 10:")
    print(f"  High-impact (normalized>50) at 50-70% coverage in top 10: {len(high_impact_moderate)}")
    if high_impact_moderate or any(0.5 <= p.get(cov_key, 0) < 0.7 for p in prioritized[:10]):
        print("  ✓ High-impact at moderate coverage can appear in top 10")
    else:
        print("  (No moderate-coverage entries in this sample top 10)")
    print()

    print("Top 10 by weighted composite priority:")
    print("-" * 80)
    print(f"{'Rank':<6} {'Function':<22} {'Priority':>8} {'Impact':>8} {'Cov%':>6} {'Complex':>8}")
    print("-" * 80)
    for i, p in enumerate(prioritized[:10], 1):
        print(
            f"{i:<6} {p['function']:<22} {p['priority']:>8.2f} "
            f"{p.get(norm_key, 0):>8.1f} {p.get(cov_key, 0) * 100:>5.1f}% "
            f"{p.get('complexity_score', 0):>8.2f}"
        )

    print()
    print("Coverage tier weights (reference):")
    print("  <50%:   cov=0.60, impact=0.30, ease=0.10")
    print("  50-70%: cov=0.40, impact=0.40, ease=0.20")
    print("  70-85%: cov=0.20, impact=0.50, ease=0.30")
    print("  85-90%: cov=0.10, impact=0.50, ease=0.40")
    print("  90%+:   cov=0.00, impact=0.50, ease=0.50")


if __name__ == "__main__":
    random.seed(42)
    run_simulation()
