"""Coverage impact analysis orchestrator - extractable business logic"""

import ast
import time
from pathlib import Path

from pytest_coverage_impact.interface.telemetry import TelemetryPort

from pytest_coverage_impact.core.config import (
    get_default_bundled_model_path,
    get_model_path_from_env,
    get_model_path_from_project_dir,
)
from pytest_coverage_impact.core.impact_calculator import (
    ImpactCalculator,
    load_coverage_data,
)
from pytest_coverage_impact.core.prioritizer import Prioritizer
from pytest_coverage_impact.gateways.call_graph import build_call_graph
from pytest_coverage_impact.gateways.progress import ProgressMonitor
from pytest_coverage_impact.gateways.utils import (
    find_function_node_in_tree,
    parse_ast_tree,
    resolve_model_path_with_auto_detect,
)
from pytest_coverage_impact.ml.complexity_estimator import ComplexityEstimator, ModelPredictionError


class CoverageImpactAnalyzer:
    """Orchestrates coverage impact analysis - testable business logic"""

    def __init__(self, project_root: Path, telemetry: TelemetryPort, source_dir: Path | None = None):
        """Initialize analyzer

        Args:
            project_root: Root directory of the project
            telemetry: Telemetry port for reporting
            source_dir: Optional source directory (auto-detected if not provided)
        """
        self.project_root = Path(project_root).resolve()
        self.telemetry = telemetry
        self.source_dir = source_dir if source_dir else self._find_source_directory()
        self._ast_cache: dict[Path, ast.AST] = {}  # Cache AST trees by file path

    def _find_source_directory(self) -> Path:
        """Find the source code directory

        Common patterns: project_name/, src/, lib/, or same as project root

        Returns:
            Path to source directory
        """
        possible_dirs = [
            self.project_root / self.project_root.name,  # e.g., snowfort/snowfort
            self.project_root / "src",
            self.project_root / "lib",
            self.project_root,  # Fallback
        ]

        for dir_path in possible_dirs:
            if dir_path.exists() and dir_path.is_dir():
                # Check if it has Python files
                python_files = list(dir_path.rglob("*.py"))
                if python_files and not any("test" in f.name for f in python_files[:10]):
                    return dir_path

        return self.project_root

    def analyze(
        self,
        coverage_file: Path | None = None,
        model_path: Path | None = None,
        progress_monitor: ProgressMonitor | None = None,
        ignored_modules: list[str] | None = None,
    ) -> dict:
        """Perform full coverage impact analysis"""
        self.telemetry.step("Initializing Analysis: Calculating hull integrity via coverage impact...")
        timings = {}

        if coverage_file is None:
            coverage_file = self.project_root / "coverage.json"

        if not coverage_file.exists():
            self.telemetry.error(f"Coverage file not found: {coverage_file}")
            raise FileNotFoundError(f"Coverage file not found: {coverage_file}")

        # Build call graph
        step_start = time.time()
        self.telemetry.step("Building Call Graph: Mapping the function lattice...")
        call_graph = build_call_graph(
            self.source_dir, progress_monitor=progress_monitor, exclude_patterns=ignored_modules
        )
        timings["build_call_graph"] = time.time() - step_start

        if len(call_graph.graph) == 0:
            raise ValueError("No functions found in codebase")

        # Load coverage data
        step_start = time.time()
        coverage_data = load_coverage_data(coverage_file)
        timings["load_coverage_data"] = time.time() - step_start

        # Calculate impact scores
        step_start = time.time()
        self.telemetry.step("Calculating Impact: Determining blast radius...")
        calculator = ImpactCalculator(call_graph, coverage_data)
        impact_scores = self._run_impact_calculation(calculator, progress_monitor)
        timings["calculate_impact_scores"] = time.time() - step_start

        # Estimate complexity with ML
        step_start = time.time()
        self.telemetry.step("Estimating Complexity: Calibrating ML sensors...")
        complexity_scores, confidence_scores = self._estimate_complexities(
            impact_scores, model_path=model_path, progress_monitor=progress_monitor
        )
        timings["estimate_complexity"] = time.time() - step_start

        # Prioritize functions
        step_start = time.time()
        self.telemetry.step("Prioritizing Tests: Optimizing the flight path...")
        prioritized = Prioritizer.prioritize_functions(impact_scores, complexity_scores, confidence_scores)
        timings["prioritize_functions"] = time.time() - step_start

        # Clear AST cache after analysis to free memory
        self._ast_cache.clear()

        return {
            "call_graph": call_graph,
            "impact_scores": impact_scores,
            "complexity_scores": complexity_scores,
            "confidence_scores": confidence_scores,
            "prioritized": prioritized,
            "timings": timings,
            "totals": coverage_data.get("totals", {}),
            "files": coverage_data.get("files", {}),
        }

    @staticmethod
    def _run_impact_calculation(calculator, progress_monitor):
        """Helper to run impact calculation (Friend)"""
        return calculator.calculate_impact_scores(progress_monitor=progress_monitor)

    def _estimate_complexities(
        self,
        impact_scores: list[dict],
        model_path: Path | None = None,
        limit: int = 100,
        progress_monitor: ProgressMonitor | None = None,
    ) -> tuple[dict[str, float], dict[str, float]]:
        """Estimate complexity scores using ML model

        Args:
            impact_scores: List of impact score dictionaries
            model_path: Optional path to ML model (auto-detected if not provided)
            limit: Maximum number of functions to analyze (for performance)
            progress_monitor: Optional progress monitor for showing progress

        Returns:
            Tuple of (complexity_scores_dict, confidence_scores_dict)
        """
        complexity_scores = {}
        confidence_scores = {}

        if model_path is None:
            # Auto-detect model path using default system
            model_path = self._get_default_model_path()

        if model_path and not model_path.exists():
            # Warn? Or just fallback.
            model_path = None

        try:
            estimator = self._load_estimator(model_path)
            task_id = self._create_progress_task(progress_monitor, limit, impact_scores)

            # Estimate complexity for top functions (limit for performance)
            progress_data = (progress_monitor, task_id)
            scores = (complexity_scores, confidence_scores)

            for _, item in enumerate(impact_scores[:limit]):
                self._process_single_complexity_estimate(estimator, item, progress_data, scores)

            if progress_monitor and task_id:
                progress_monitor.complete_task(task_id)

        # JUSTIFICATION: Orchestrator must catch model errors to return partial results safely
        except Exception:  # pylint: disable=broad-exception-caught
            # Model loading/estimation failed - return empty scores
            pass

        return complexity_scores, confidence_scores

    def _load_estimator(self, model_path: Path | None) -> ComplexityEstimator:
        """Load the ML estimator, falling back to the heuristic when the model is unusable."""
        try:
            return ComplexityEstimator(model_path)
        # JUSTIFICATION: A corrupt or version-incompatible pickle can raise almost anything
        except Exception as e:  # pylint: disable=broad-exception-caught
            self.telemetry.warning(f"Could not load model {model_path} ({e}); using heuristic complexity")
            return ComplexityEstimator(None)

    def _create_progress_task(self, progress_monitor, limit, impact_scores):
        """Create progress task for complexity estimation"""
        if not progress_monitor:
            return None
        return progress_monitor.add_task("[cyan]Estimating complexity", total=min(limit, len(impact_scores)))

    @staticmethod
    def _advance_progress(progress_monitor, task_id):
        """Advance progress by 1 step"""
        if progress_monitor and task_id:
            progress_monitor.update(task_id, advance=1)

    def _process_single_complexity_estimate(self, estimator, item, progress_data, scores):
        """Process complexity estimation for a single function"""
        progress_monitor, task_id = progress_data
        complexity_scores, confidence_scores = scores
        func_file = self.source_dir / item["file"]

        if not func_file.exists():
            self._advance_progress(progress_monitor, task_id)
            return

        try:
            # Update progress with current function
            if progress_monitor and task_id:
                func_name = item["function"].split("::")[-1]
                progress_monitor.update_description(task_id, f"[cyan]Estimating complexity: {func_name}")

            score, lower, upper = self._estimate_function_complexity(
                estimator, func_file, item["line"], item["function"]
            )

            if score is not None:
                complexity_scores[item["function"]] = score
                self._update_confidence_scores(confidence_scores, item["function"], lower, upper)

            self._advance_progress(progress_monitor, task_id)
        # JUSTIFICATION: Functional error in one function estimation should not crash the batch process
        except Exception:  # pylint: disable=broad-exception-caught
            self._advance_progress(progress_monitor, task_id)

    @staticmethod
    def _update_confidence_scores(confidence_scores, function_name, lower, upper):
        """Calculate and update confidence scores"""
        if lower is not None and upper is not None:
            interval_width = upper - lower
            confidence = max(0.0, min(1.0, 1.0 - interval_width))
            confidence_scores[function_name] = confidence

    def _get_default_model_path(self) -> Path | None:
        """Get default model path using config system (without pytest config object)

        Returns:
            Path to model file, or None if not found
        """
        # Priority 1: Environment variable
        model_path = get_model_path_from_env(self.project_root)
        if model_path:
            return model_path

        # Priority 2: Project directory (user-trained model)
        model_path = get_model_path_from_project_dir(self.project_root)
        if model_path:
            return model_path

        # Priority 3: Plugin directory (default bundled model)
        return get_default_bundled_model_path()

    def _get_ast_tree(self, func_file: Path) -> ast.AST | None:
        """Get AST tree for a file, using cache if available

        Args:
            func_file: Path to Python source file

        Returns:
            AST tree, or None if parsing failed
        """
        # Check cache first
        if func_file in self._ast_cache:
            return self._ast_cache[func_file]

        # Parse and cache
        tree = parse_ast_tree(func_file)
        if tree:
            self._ast_cache[func_file] = tree
        return tree

    def _estimate_function_complexity(
        self,
        estimator: ComplexityEstimator,
        func_file: Path,
        line_num: int,
        _func_signature: str,
    ) -> tuple[float | None, float | None, float | None]:
        """Estimate complexity for a single function

        Args:
            estimator: ComplexityEstimator instance
            func_file: Path to function's source file
            line_num: Line number of function definition
            func_signature: Function signature for error context

        Returns:
            Tuple of (score, lower_bound, upper_bound) or (None, None, None) if failed
        """

        # Get AST tree (uses cache)
        tree = self._get_ast_tree(func_file)
        if not tree:
            return None, None, None

        # Find function node in cached tree
        func_node = find_function_node_in_tree(tree, line_num)
        if not func_node:
            return None, None, None

        try:
            score, lower, upper = estimator.estimate_complexity(func_node, tree, str(func_file))
        except ModelPredictionError as e:
            # typically a scikit-learn version mismatch: every prediction would fail the same way
            self.telemetry.warning(f"Model prediction failed ({e}); using heuristic complexity")
            estimator.model = None
            score, lower, upper = estimator.estimate_complexity(func_node, tree, str(func_file))
        return score, lower, upper

    def get_model_path(self, cli_model_path: str | None = None) -> Path | None:
        """Get ML model path using priority order

        Args:
            cli_model_path: Optional CLI-provided model path (highest priority)

        Returns:
            Path to model file, or None if not found
        """
        if cli_model_path:
            return resolve_model_path_with_auto_detect(cli_model_path, self.project_root)

        # Use config system (pytest.ini, env var, defaults)
        return self._get_default_model_path()
