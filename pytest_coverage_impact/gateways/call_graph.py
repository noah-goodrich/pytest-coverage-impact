"""AST-based call graph builder for analyzing function dependencies"""

import ast
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from pytest_coverage_impact.gateways.utils import extract_method_name_from_full_name


@dataclass
class FunctionMetadata:
    """Metadata for a function definition"""

    full_name: str
    file_path: str
    line: int
    is_method: bool = False
    class_name: str | None = None


def _module_level_imports(tree: ast.AST):
    """Yield the ``from`` imports that run at module level (also inside ``if`` and ``try``)"""
    pending = list(getattr(tree, "body", []))
    while pending:
        node = pending.pop(0)
        if isinstance(node, ast.ImportFrom):
            yield node
        elif isinstance(node, (ast.If, ast.Try, ast.With)):
            pending[:0] = [*node.body, *getattr(node, "orelse", []), *getattr(node, "finalbody", [])]
            pending[:0] = [h_node for handler in getattr(node, "handlers", []) for h_node in handler.body]


class CallGraph:
    """Represents the call graph of a codebase"""

    def __init__(self):
        self.graph: dict[str, dict] = defaultdict(
            lambda: {
                "calls": set(),  # Functions this function calls
                "called_by": set(),  # Functions that call this function
                "file": None,
                "line": None,
                "is_method": False,
                "class_name": None,
            }
        )
        self._impact_cache: dict[str, int] = {}
        # file -> {local name: (module, relative level, original name)} for ``from m import n``
        self.from_imports: dict[str, dict[str, tuple[str, int, str]]] = {}
        # file -> [(module, relative level)] for ``from m import *``
        self.star_imports: dict[str, list[tuple[str, int]]] = {}
        self.project_files: set[str] = set()
        # name of the analysed directory; ``from <name>.mod import f`` is relative to it
        self.root_name = ""
        self._module_file_cache: dict[tuple[str, int, str], list[str]] = {}

    def add_imports(self, file_path: str, tree: ast.AST) -> None:
        """Record the ``from ... import`` names of a file so bare calls can follow them

        Module-level imports win. Imports made inside functions only fill names the module
        level does not bind, so one function's local import cannot rebind the others.
        """
        self.project_files.add(file_path.replace("\\", "/"))
        named: dict[str, tuple[str, int, str]] = {}
        stars: list[tuple[str, int]] = []
        module_level = list(_module_level_imports(tree))
        local = [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n not in module_level]
        for node in module_level:
            self._record_import(node, named, stars, overwrite=True)
        for node in local:
            self._record_import(node, named, stars, overwrite=False)
        self.from_imports[file_path] = named
        self.star_imports[file_path] = stars

    @staticmethod
    def _record_import(node: ast.ImportFrom, named: dict, stars: list, overwrite: bool) -> None:
        """Add the names bound by one ``from`` import to a file's tables"""
        for alias in node.names:
            if alias.name == "*":
                stars.append((node.module or "", node.level))
            elif overwrite:
                named[alias.asname or alias.name] = (node.module or "", node.level, alias.name)
            else:
                named.setdefault(alias.asname or alias.name, (node.module or "", node.level, alias.name))

    def add_function(self, metadata: FunctionMetadata) -> None:
        """Add a function definition to the graph"""
        self.graph[metadata.full_name]["file"] = metadata.file_path
        self.graph[metadata.full_name]["line"] = metadata.line
        self.graph[metadata.full_name]["is_method"] = metadata.is_method
        self.graph[metadata.full_name]["class_name"] = metadata.class_name

    def add_call(self, caller: str, callee: str) -> None:
        """Add a call relationship: caller → callee"""
        self.graph[caller]["calls"].add(callee)
        self.graph[callee]["called_by"].add(caller)

    def _build_class_methods_mapping(self) -> dict[str, list[str]]:
        """Build mapping of class methods: {ClassName.method_name: [full_names]}

        Returns:
            Dictionary mapping class method keys to lists of full function names
        """
        class_methods: dict[str, list[str]] = defaultdict(list)

        for full_name, func_data in self.graph.items():
            class_name = func_data.get("class_name")
            if class_name:
                # Extract method name from full_name like "logger.py::SnowfortLogger.error"
                if "::" in full_name and "." in full_name:
                    method_name = extract_method_name_from_full_name(full_name)
                    key = f"{class_name}.{method_name}"
                    class_methods[key].append(full_name)

        return class_methods

    def _build_module_functions_mapping(self) -> dict[str, list[str]]:
        """Map bare function names to the full names of module-level definitions."""
        module_functions: dict[str, list[str]] = defaultdict(list)
        for full_name, func_data in self.graph.items():
            if func_data.get("file") and not func_data.get("class_name"):
                module_functions[full_name.rsplit("::", 1)[-1]].append(full_name)
        return module_functions

    def _module_files(self, module: str, level: int, importing_file: str) -> list[str]:
        """Project files that an import statement in ``importing_file`` can refer to.

        Empty when the module lives outside the project (standard library, third party).
        """
        importing_dir = importing_file.replace("\\", "/").rpartition("/")[0]
        key = (module, level, importing_dir if level else "")
        if key not in self._module_file_cache:
            self._module_file_cache[key] = self._find_module_files(module, level, importing_dir)
        return self._module_file_cache[key]

    def _find_module_files(self, module: str, level: int, importing_dir: str) -> list[str]:
        """Match a dotted module path against the files of the graph"""
        parts = [part for part in module.split(".") if part]
        files = self.project_files | {data["file"] for data in self.graph.values() if data.get("file")}
        if level:
            base = importing_dir.split("/") if importing_dir else []
            wanted = [[*base[: max(len(base) - (level - 1), 0)], *parts]]
        else:
            # when the analysed directory is the package itself, its name is not in the file paths
            # and only imports that name it can refer to its files
            wanted = [] if "__init__.py" in files else [parts]
            if parts and parts[0] == self.root_name:
                wanted.append(parts[1:])

        paths = []
        for path in wanted:
            joined = "/".join(path)
            paths += [f"{joined}.py", f"{joined}/__init__.py"] if joined else ["__init__.py"]
        return sorted(f for f in files if any(self._file_matches(f, path, files, bool(level)) for path in paths))

    @staticmethod
    def _file_matches(file_path: str, path: str, files: set[str], exact_only: bool) -> bool:
        """True when ``file_path`` is ``path``, or sits below a source root such as ``src/``

        A directory that is a package is not a source root: ``from logging import x`` must not
        match ``pkg/logging.py``.
        """
        if file_path == path:
            return True
        if exact_only or not file_path.endswith(f"/{path}"):
            return False
        prefix = file_path[: -len(path) - 1]
        return f"{prefix}/__init__.py" not in files

    def _resolve_name_in_file(
        self, file_path: str, name: str, module_functions: dict[str, list[str]], seen: set[tuple[str, str]]
    ) -> list[str]:
        """Find the module-level definitions a bare ``name`` refers to inside ``file_path``.

        A definition in the file itself wins. Otherwise the name must come from a project
        module through ``from ... import``, possibly re-exported by a package. Builtins,
        names from outside the project and names that are not defined anywhere stay unlinked.
        """
        if (file_path, name) in seen:
            return []
        seen.add((file_path, name))

        own = [full for full in module_functions.get(name, []) if full.split("::", 1)[0] == file_path]
        if own:
            return own

        binding = self.from_imports.get(file_path, {}).get(name)
        if binding:
            sources = [binding]
        else:
            sources = [(module, level, name) for module, level in self.star_imports.get(file_path, [])]

        resolved: list[str] = []
        for module, level, original in sources:
            for target in self._module_files(module, level, file_path):
                resolved.extend(self._resolve_name_in_file(target, original, module_functions, seen))
        return resolved

    def _resolve_function_call(
        self, call: str, caller_name: str, caller_data: dict, module_functions: dict[str, list[str]]
    ) -> tuple[list[str], list[str]]:
        """Resolve a bare call such as ``helper()`` to module-level definitions.

        Follows the caller file's own definitions and its ``from ... import`` names.
        Recursion is not linked. The raw call is replaced only when a definition was found.
        """
        file_path = caller_data["file"]
        if not file_path:
            return [], []
        targets = self._resolve_name_in_file(file_path, call, module_functions, set())
        resolved = [name for name in targets if name != caller_name]
        return (resolved, [call]) if targets else ([], [])

    def _resolve_method_call(self, call: str, class_methods: dict[str, list[str]]) -> tuple[list[str], list[str]]:
        """Resolve a single method call to actual method definitions

        Args:
            call: Method call string (e.g., "logger.error" or "self.logger.error")
            class_methods: Mapping of class methods

        Returns:
            Tuple of (calls_to_add, calls_to_remove)
        """
        if "." not in call:
            return [], []

        parts = call.split(".")
        calls_to_add = []
        calls_to_remove = []

        if len(parts) == 2:
            # Simple case: logger.error
            method_name = parts[1]
            matches = self._find_method_matches(method_name, class_methods)
            if matches:
                calls_to_add.extend(matches)
                calls_to_remove.append(call)

        elif len(parts) == 3:
            # Nested: self.logger.error
            method_name = parts[-1]
            matches = self._find_method_matches(method_name, class_methods)
            if matches:
                calls_to_add.extend(matches)
                calls_to_remove.append(call)

        return calls_to_add, calls_to_remove

    def _find_method_matches(self, method_name: str, class_methods: dict[str, list[str]]) -> list[str]:
        """Find all method definitions matching a method name

        Args:
            method_name: Name of the method to find
            class_methods: Mapping of class methods

        Returns:
            List of matching method full names
        """
        matches = []
        for class_method_key, method_definitions in class_methods.items():
            _, method = class_method_key.split(".", 1)
            if method == method_name:
                matches.extend(method_definitions)

        return matches

    def _update_calls_for_caller(
        self,
        caller_name: str,
        caller_data: dict,
        calls_to_add: list[str],
        calls_to_remove: list[str],
    ) -> None:
        """Update call graph for a caller with resolved method calls

        Args:
            caller_name: Name of the calling function
            caller_data: Dictionary containing caller's call graph data
            calls_to_add: List of resolved method calls to add
            calls_to_remove: List of unresolved method calls to remove
        """
        for call_to_remove in calls_to_remove:
            caller_data["calls"].discard(call_to_remove)
            # Remove from called_by as well
            if call_to_remove in self.graph:
                self.graph[call_to_remove]["called_by"].discard(caller_name)

        for call_to_add in calls_to_add:
            caller_data["calls"].add(call_to_add)
            self.graph[call_to_add]["called_by"].add(caller_name)

    def resolve_method_calls(self, progress_monitor=None) -> None:
        """Resolve method calls like logger.error() and bare calls like helper() to definitions

        This matches calls like:
        - logger.error() → SnowfortLogger.error()
        - self.logger.error() → SnowfortLogger.error()
        - obj.method() → ClassName.method()

        Args:
            progress_monitor: Optional progress monitor for showing progress
        """
        self._module_file_cache = {}
        class_methods = self._build_class_methods_mapping()
        module_functions = self._build_module_functions_mapping()

        # Create progress task if monitor provided
        task_id = None
        if progress_monitor:
            total_callers = len(self.graph)
            task_id = progress_monitor.add_task("[yellow]Resolving method calls", total=total_callers)

        # Resolve calls for each caller
        for idx, (caller_name, caller_data) in enumerate(list(self.graph.items())):
            calls_to_remove = []
            calls_to_add = []

            for call in caller_data["calls"]:
                if "." not in call:
                    new_calls_to_add, new_calls_to_remove = self._resolve_function_call(
                        call, caller_name, caller_data, module_functions
                    )
                else:
                    new_calls_to_add, new_calls_to_remove = self._resolve_method_call(call, class_methods)
                calls_to_add.extend(new_calls_to_add)
                calls_to_remove.extend(new_calls_to_remove)

            # Update calls
            if calls_to_add or calls_to_remove:
                self._update_calls_for_caller(caller_name, caller_data, calls_to_add, calls_to_remove)

            # Update progress
            if progress_monitor and task_id:
                if (idx + 1) % 100 == 0 or idx == len(self.graph) - 1:
                    progress_monitor.update(
                        task_id,
                        advance=1,
                        description=f"[yellow]Resolving method calls: {idx + 1}/{total_callers}",
                    )

        if progress_monitor and task_id:
            progress_monitor.complete_task(task_id)

    def calculate_all_impacts(self) -> dict[str, int]:
        """Calculate impact scores for all functions using dynamic programming

        Impact = direct_callers + sum(impact of all direct_callers)
        This is much faster than calling get_impact() for each function individually.

        Callers are counted per component of mutually recursive functions (strongly connected
        components), so the result does not depend on the order the functions are visited in.
        Functions in the same cycle share one impact.

        Returns:
            Dictionary mapping function names to their impact scores
        """
        impacts: dict[str, int] = {}
        # Callers' components come out of Tarjan's algorithm before the components they call,
        # so every external caller already has its impact when a component is computed.
        for component in self._strongly_connected_components():
            members = set(component)
            total = 0
            for func_name in component:
                for caller in self.graph[func_name]["called_by"]:
                    total += 1
                    if caller not in members:
                        total += impacts[caller]
            # functions in a cycle call each other, so they share one impact
            for func_name in component:
                impacts[func_name] = total

        self._impact_cache = impacts
        return dict(impacts)

    def _strongly_connected_components(self) -> list[list[str]]:
        """Tarjan's algorithm over the ``called_by`` edges, without recursion"""
        index: dict[str, int] = {}
        low: dict[str, int] = {}
        on_stack: set[str] = set()
        stack: list[str] = []
        components: list[list[str]] = []

        for root in list(self.graph):
            if root in index:
                continue
            index[root] = low[root] = len(index)
            stack.append(root)
            on_stack.add(root)
            work = [(root, iter(self.graph[root]["called_by"]))]
            while work:
                node, callers = work[-1]
                for caller in callers:
                    if caller not in index:
                        index[caller] = low[caller] = len(index)
                        stack.append(caller)
                        on_stack.add(caller)
                        work.append((caller, iter(self.graph[caller]["called_by"])))
                        break
                    if caller in on_stack:
                        low[node] = min(low[node], index[caller])
                else:
                    work.pop()
                    if work:
                        parent = work[-1][0]
                        low[parent] = min(low[parent], low[node])
                    if low[node] == index[node]:
                        components.append(self._pop_component(stack, on_stack, node))
        return components

    @staticmethod
    def _pop_component(stack: list[str], on_stack: set[str], root: str) -> list[str]:
        """Pop the members of the component rooted at ``root`` off Tarjan's stack"""
        component = []
        while True:
            member = stack.pop()
            on_stack.discard(member)
            component.append(member)
            if member == root:
                return component

    def get_impact(self, function_name: str) -> int:
        """Calculate total impact (direct + indirect callers) for a function

        Uses cached results from calculate_all_impacts() - always call calculate_all_impacts()
        first for best performance.
        """
        # Get from cache (should be populated by calculate_all_impacts)
        return self._impact_cache.get(function_name, 0)


class CallGraphVisitor(ast.NodeVisitor):
    """AST visitor for extracting function calls"""

    def __init__(self):
        self.calls: set[str] = set()

    def visit(self, node: ast.AST) -> None:
        """Override visit to dispatch custom method names"""
        if isinstance(node, ast.Call):
            self.extract_call(node)
        self.generic_visit(node)

    def extract_call(self, node: ast.Call) -> None:
        """Extract function calls from AST"""
        if isinstance(node.func, ast.Name):
            # Direct function call: function()
            self.calls.add(node.func.id)
        elif isinstance(node.func, ast.Attribute):
            # Method call: obj.method()
            if isinstance(node.func.value, ast.Name):
                self.calls.add(f"{node.func.value.id}.{node.func.attr}")
            elif isinstance(node.func.value, ast.Attribute):
                # Nested attribute: obj.attr.method()
                attr_chain = self._get_attribute_chain(node.func.value)
                if attr_chain:
                    self.calls.add(f"{attr_chain}.{node.func.attr}")

    def _get_attribute_chain(self, node: ast.Attribute) -> str | None:
        """Build attribute chain string for nested attributes"""
        if isinstance(node.value, ast.Name):
            return f"{node.value.id}.{node.attr}"
        if isinstance(node.value, ast.Attribute):
            parent = self._get_attribute_chain(node.value)
            return f"{parent}.{node.attr}" if parent else None
        return None


class FunctionVisitor(ast.NodeVisitor):
    """Visitor to extract functions and their class context"""

    def __init__(self, call_graph, file_path_rel):
        self.call_graph = call_graph
        self.file_path_rel = file_path_rel
        self.current_class = None
        self.is_interface_class = False

    # JUSTIFICATION: Required by ast.NodeVisitor interface which uses camelCase for visit_ methods
    def visit_ClassDef(self, node: ast.ClassDef):  # pylint: disable=invalid-name
        """Track current class and check if it's an interface"""
        old_class = self.current_class
        old_is_interface = self.is_interface_class

        self.current_class = node.name
        self.is_interface_class = self._check_if_interface(node)

        self.generic_visit(node)

        self.current_class = old_class
        self.is_interface_class = old_is_interface

    # JUSTIFICATION: Required by ast.NodeVisitor interface which uses camelCase for visit_ methods
    def visit_FunctionDef(self, node: ast.FunctionDef):  # pylint: disable=invalid-name
        """Extract function definition"""
        func_name = node.name

        # Skip private/dunder methods
        if func_name.startswith("__") and func_name.endswith("__"):
            self.generic_visit(node)
            return

        # Filter out interface stubs and empty methods
        if self.is_interface_class or self._is_empty_function(node):
            self.generic_visit(node)
            return

        # Build full function identifier
        if self.current_class:
            full_name = f"{self.file_path_rel}::{self.current_class}.{func_name}"
            is_method = True
            class_name = self.current_class
        else:
            full_name = f"{self.file_path_rel}::{func_name}"
            is_method = False
            class_name = None

        # Add function to graph
        self.call_graph.add_function(
            FunctionMetadata(
                full_name=full_name,
                file_path=self.file_path_rel,
                line=node.lineno,
                is_method=is_method,
                class_name=class_name,
            )
        )

        # Extract calls within this function
        visitor = CallGraphVisitor()
        self._run_visitor(visitor, node)

        # Add call relationships; a parameter shadows any function of the same name
        parameters = {arg.arg for arg in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs)}
        parameters.update(arg.arg for arg in (node.args.vararg, node.args.kwarg) if arg)
        for called_func in visitor.calls - parameters:
            self.call_graph.add_call(caller=full_name, callee=called_func)

        self.generic_visit(node)

    # JUSTIFICATION: Required by ast.NodeVisitor interface which uses camelCase for visit_ methods
    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef):  # pylint: disable=invalid-name
        """Treat ``async def`` exactly like ``def``"""
        self.visit_FunctionDef(node)

    def _check_if_interface(self, node):
        """Check if class inherits from Protocol or ABC"""
        for base in node.bases:
            # Match 'Protocol', 'ABC', 'typing.Protocol', 'abc.ABC'
            if isinstance(base, ast.Name) and base.id in ("Protocol", "ABC"):
                return True
            if isinstance(base, ast.Attribute) and base.attr in ("Protocol", "ABC"):
                return True
        return False

    def _is_empty_function(self, node):
        """Check if function only contains docstrings, ellipsis, or pass"""
        for stmt in node.body:
            # Skip docstrings and Ellipsis (...)
            if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
                continue
            # Skip pass
            if isinstance(stmt, ast.Pass):
                continue
            # Skip raise NotImplementedError
            if isinstance(stmt, ast.Raise):
                if isinstance(stmt.exc, ast.Name) and stmt.exc.id == "NotImplementedError":
                    continue
                if (
                    isinstance(stmt.exc, ast.Call)
                    and isinstance(stmt.exc.func, ast.Name)
                    and stmt.exc.func.id == "NotImplementedError"
                ):
                    continue
            # If we found anything else, it's not empty
            return False
        return True

    @staticmethod
    def _run_visitor(visitor, node):
        """Helper to run AST visitor (Friend)"""
        visitor.visit(node)


def find_python_files(root: Path, exclude_patterns: list[str] | None = None) -> list[Path]:
    """Find all Python files in the codebase

    Args:
        root: Root directory to search
        exclude_patterns: List of patterns to exclude from file paths relative to root
                         (e.g., ['test', '__pycache__'])

    Returns:
        List of Python file paths
    """
    if exclude_patterns is None:
        exclude_patterns = ["test", "__pycache__"]

    files = []
    root_path = Path(root).resolve()

    for path in root_path.rglob("*.py"):
        # Get path relative to root for pattern matching
        try:
            rel_path = path.relative_to(root_path)
            parts = rel_path.parts

            # Check if any path component matches exclude patterns
            # Or if it's a hidden directory
            is_excluded = False
            for part in parts:
                if part.startswith("."):
                    is_excluded = True
                    break
                if any(pattern == part or f"{pattern}/" in str(rel_path) for pattern in exclude_patterns):
                    is_excluded = True
                    break

            # Additional check: skip files that ARE tests themselves (usually start with test_)
            if any(part.startswith("test_") for part in parts):
                is_excluded = True

            if not is_excluded:
                files.append(path)
        except ValueError:
            # Path is outside root, skip
            continue

    return files


def build_call_graph(
    root: Path,
    package_prefix: str | None = None,
    progress_monitor=None,
    exclude_patterns: list[str] | None = None,
) -> CallGraph:
    """Build call graph from codebase AST

    Args:
        root: Root directory of the codebase
        package_prefix: Optional package prefix to filter functions (e.g., "snowfort/")
        progress_monitor: Optional progress monitor for showing progress
        exclude_patterns: Optional list of patterns to exclude
    """
    call_graph = CallGraph()
    files = find_python_files(root, exclude_patterns=exclude_patterns)
    root_path = Path(root).resolve()
    call_graph.root_name = root_path.name

    # Create progress task for file parsing
    file_task_id = None
    if progress_monitor:
        file_task_id = progress_monitor.add_task("[green]Parsing files", total=len(files))

    for file_path in files:
        try:
            with open(file_path, encoding="utf-8") as f:
                content = f.read()

            tree = ast.parse(content, filename=str(file_path))
            file_path_rel = str(file_path.relative_to(root_path))

            # Filter by package prefix if provided (at file level)
            if package_prefix and not file_path_rel.startswith(package_prefix):
                # Prefix might be part of the path, startswith is safer.
                # e.g. prefix "pytest_coverage_impact", file "pytest_coverage_impact/plugin.py"
                continue

            # Extract all function and method definitions
            visitor = FunctionVisitor(call_graph, file_path_rel)
            _run_visitor(visitor, tree)
            call_graph.add_imports(file_path_rel, tree)

            # Update progress with current file
            if progress_monitor and file_task_id:
                file_name = _get_filename(file_path_rel)
                progress_monitor.update_description(file_task_id, f"[green]Parsing files: {file_name}")
                progress_monitor.update(file_task_id, advance=1)

        except (OSError, SyntaxError, UnicodeDecodeError):
            # Skip files that can't be parsed
            if progress_monitor and file_task_id:
                progress_monitor.update(file_task_id, advance=1)
            continue

    # After building the graph, resolve method calls
    _resolve_calls(call_graph, progress_monitor)

    if progress_monitor and file_task_id:
        progress_monitor.complete_task(file_task_id)

    return call_graph


def _run_visitor(visitor, tree):
    """Helper to run AST visitor (Friend)"""
    visitor.visit(tree)


def _get_filename(path_str):
    """Helper to get filename from path (Friend)"""
    return path_str.rsplit("/", 1)[-1]


def _resolve_calls(call_graph, progress_monitor):
    """Helper to resolve method calls (Friend)"""
    call_graph.resolve_method_calls(progress_monitor=progress_monitor)
