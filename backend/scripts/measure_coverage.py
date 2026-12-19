"""Zero-dependency Python stdlib `trace` statement coverage runner for `backend/app/`."""

from __future__ import annotations

import argparse
import ast
import sys
import trace
from collections import defaultdict
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
APP_DIR = BACKEND_DIR / "app"


def _executable_lines(py_file: Path) -> set[int]:
    """Collect approximate executable statement lines using Python AST (excluding docstrings)."""
    source = py_file.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(py_file))
    lines: set[int] = set()

    def _is_docstring(node: ast.stmt) -> bool:
        return (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        )

    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = node.body
            for idx, stmt in enumerate(body):
                if idx == 0 and _is_docstring(stmt):
                    continue
                if hasattr(stmt, "lineno"):
                    lines.add(stmt.lineno)
        elif isinstance(node, ast.stmt) and not _is_docstring(node):
            if isinstance(
                node,
                (
                    ast.Import,
                    ast.ImportFrom,
                    ast.Assign,
                    ast.AnnAssign,
                    ast.AugAssign,
                    ast.Return,
                    ast.Raise,
                    ast.Assert,
                    ast.Delete,
                    ast.If,
                    ast.For,
                    ast.AsyncFor,
                    ast.While,
                    ast.With,
                    ast.AsyncWith,
                    ast.Try,
                    ast.Expr,
                    ast.Break,
                    ast.Continue,
                ),
            ):
                if hasattr(node, "lineno"):
                    lines.add(node.lineno)
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure backend statement coverage using stdlib trace.")
    parser.add_argument(
        "--min-coverage",
        type=float,
        default=60.0,
        help="Minimum required overall statement coverage percentage.",
    )
    args = parser.parse_args()

    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))

    tracer = trace.Trace(count=True, trace=False)
    exit_code = tracer.runfunc(pytest.main, ["-q"])
    if exit_code != 0:
        print(f"pytest exited with code {exit_code}; aborting coverage pass.")
        return int(exit_code)

    results = tracer.results()
    hit_by_file: dict[Path, set[int]] = defaultdict(set)
    for (filename, lineno), count in results.counts.items():
        if count <= 0:
            continue
        try:
            resolved = Path(filename).resolve()
        except OSError:
            continue
        if APP_DIR in resolved.parents:
            hit_by_file[resolved].add(lineno)

    pkg_totals: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    total_exec = 0
    total_hit = 0

    print("\n=== Backend Statement Coverage (Python stdlib `trace` + AST) ===")
    print("Note: Measures executed AST statement lines during pytest; excludes tests/ and .venv/.")
    print(f"{'Package':<24} {'Hit':>7} {'Total':>7} {'Coverage':>9}")
    print("-" * 51)

    for py_file in sorted(APP_DIR.rglob("*.py")):
        if py_file.name == "__pycache__":
            continue
        exec_lines = _executable_lines(py_file)
        if not exec_lines:
            continue
        hits = hit_by_file.get(py_file.resolve(), set()) & exec_lines
        rel_parts = py_file.relative_to(APP_DIR).parts
        pkg = rel_parts[0] if len(rel_parts) > 1 else "(root)"
        pkg_totals[pkg][0] += len(hits)
        pkg_totals[pkg][1] += len(exec_lines)
        total_hit += len(hits)
        total_exec += len(exec_lines)

    for pkg in sorted(pkg_totals):
        h, t = pkg_totals[pkg]
        pct = (100.0 * h / t) if t else 0.0
        print(f"{pkg:<24} {h:>7} {t:>7} {pct:>8.2f}%")

    overall_pct = (100.0 * total_hit / total_exec) if total_exec else 0.0
    print("-" * 51)
    print(f"{'TOTAL':<24} {total_hit:>7} {total_exec:>7} {overall_pct:>8.2f}%")

    if overall_pct < args.min_coverage:
        print(f"FAIL: Coverage {overall_pct:.2f}% is below threshold {args.min_coverage:.2f}%.")
        return 1
    print(f"PASS: Coverage {overall_pct:.2f}% meets minimum threshold {args.min_coverage:.2f}%.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
