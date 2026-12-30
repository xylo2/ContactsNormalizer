# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Exécute tous les tests unitaires en parallèle et mesure la couverture."""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import io
import os
import sys
import tempfile
import time
import unittest
import warnings
from typing import Any, Dict, List, Optional, Tuple

TESTS_DIR: str = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR: str = os.path.dirname(TESTS_DIR)
SRC_DIR: str = os.path.join(ROOT_DIR, "src")
for _p in (ROOT_DIR, SRC_DIR):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)


class TimedTextTestResult(unittest.TextTestResult):
    """Enregistre la durée individuelle de chaque test unitaire."""

    def __init__(self, stream: Any, descriptions: bool, verbosity: int) -> None:
        super().__init__(stream, descriptions, verbosity)
        self._test_starts: Dict[str, float] = {}
        self.test_timings: List[Tuple[float, str]] = []

    def startTest(self, test: unittest.TestCase) -> None:
        self._test_starts[test.id()] = time.perf_counter()
        super().startTest(test)

    def stopTest(self, test: unittest.TestCase) -> None:
        start_t: Optional[float] = self._test_starts.pop(test.id(), None)
        if start_t is not None:
            self.test_timings.append((time.perf_counter() - start_t, test.id()))
        super().stopTest(test)


def _build_coverage_obj(data_file: Optional[str] = None) -> Optional[Any]:
    """Instancie coverage.Coverage sur src/contact_normalizer et tools."""
    try:
        import coverage  # type: ignore[import-not-found]
    except ImportError:
        return None
    kw: Dict[str, Any] = {
        "source": [
            os.path.join(ROOT_DIR, "src", "contact_normalizer"),
            os.path.join(ROOT_DIR, "tools"),
        ],
        "omit": ["*/__init__.py", "*/tests/*", "*/.venv/*", "*/venv/*"],
    }
    if data_file:
        kw["data_file"] = data_file
    return coverage.Coverage(**kw)


def _run_single_test_module(
    mod_name: str, cov_dir: Optional[str]
) -> Tuple[str, bool, int, str, List[Tuple[float, str]], Optional[str]]:
    """Exécute un module de test isolé avec sa propre base coverage."""
    cov_file: Optional[str] = (
        os.path.join(cov_dir, f".coverage.{mod_name}") if cov_dir else None
    )
    cov = _build_coverage_obj(data_file=cov_file)
    if cov is not None:
        cov.start()
    buf = io.StringIO()
    suite = unittest.TestLoader().loadTestsFromName(f"tests.{mod_name}")
    runner = unittest.TextTestRunner(
        stream=buf, verbosity=1, warnings="default", resultclass=TimedTextTestResult
    )
    result: Any = runner.run(suite)
    if cov is not None:
        cov.stop()
        cov.save()
    return (
        mod_name,
        result.wasSuccessful(),
        result.testsRun,
        buf.getvalue(),
        list(getattr(result, "test_timings", [])),
        cov_file,
    )


def _format_coverage_summary(cov: Any, show_missing: bool = True) -> None:
    """Affiche le tableau synthétique de couverture par module."""
    buf = io.StringIO()
    total_pct: float = cov.report(file=buf, show_missing=True, skip_empty=True)
    rows: List[Tuple[float, str, int, int, str]] = []
    for line in buf.getvalue().splitlines():
        parts = line.split()
        if len(parts) < 4 or parts[0] in {"Name", "TOTAL"} or line.startswith("-"):
            continue
        pct_idx = next((i for i, p in enumerate(parts) if p.endswith("%")), -1)
        if pct_idx >= 3:
            pct = float(parts[pct_idx].rstrip("%"))
            stmts, miss = int(parts[pct_idx - 2]), int(parts[pct_idx - 1])
            rel = os.path.relpath(" ".join(parts[: pct_idx - 2]), ROOT_DIR).replace(
                "\\", "/"
            )
            rows.append((pct, rel, stmts, miss, " ".join(parts[pct_idx + 1 :]).strip()))
    rows.sort()
    print(f"{'Module':<46} | {'Couv.':>6} | {'Statut':<7} | {'Lignes'}", flush=True)
    print("-" * 76, flush=True)
    for pct, rel, stmts, miss, _ in rows:
        st = "OK" if pct >= 85.0 else ("MOYEN" if pct >= 70.0 else "BAS")
        print(f"{rel:<46} | {pct:5.1f}% | {st:<7} | {stmts - miss}/{stmts}", flush=True)
    print("-" * 76, flush=True)
    print(f"{'COUVERTURE GLOBALE':<46} | {total_pct:5.1f}%", flush=True)
    if show_missing:
        for pct, rel, _, miss, rng in rows:
            if miss > 0 and rng:
                print(f"- {rel} ({pct:.1f}%) : lignes {rng}", flush=True)


def main() -> None:
    """Point d'entrée CLI pour exécuter toute la suite de tests en parallèle."""
    t_start = time.perf_counter()
    warnings.simplefilter("default")
    parser = argparse.ArgumentParser(description="Lance les tests en parallèle.")
    parser.add_argument("--no-missing", action="store_true")
    parser.add_argument(
        "-j", "--workers", type=int, default=min(4, os.cpu_count() or 2)
    )
    args = parser.parse_args()
    mods = sorted(
        fn[:-3]
        for fn in os.listdir(TESTS_DIR)
        if fn.startswith("test_") and fn.endswith(".py")
    )
    timings: List[Tuple[float, str]] = []
    total_run, failed = 0, 0
    with tempfile.TemporaryDirectory(prefix="cov_contacts_") as cov_dir:
        cov_files: List[str] = []
        with ProcessPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futs = [pool.submit(_run_single_test_module, m, cov_dir) for m in mods]
            for fut in as_completed(futs):
                mod_n, ok, cnt, out_txt, mod_t, c_file = fut.result()
                total_run += cnt
                timings.extend(mod_t)
                if c_file and os.path.isfile(c_file):
                    cov_files.append(c_file)
                if not ok:
                    failed += 1
                    print(f"\n[ÉCHEC] {mod_n}\n{out_txt}", flush=True)
                else:
                    print(f"  [OK] {mod_n} ({cnt} test(s))", flush=True)
        if failed > 0:
            sys.exit(1)
        final_cov = _build_coverage_obj(data_file=os.path.join(ROOT_DIR, ".coverage"))
        if final_cov is not None and cov_files:
            final_cov.combine(data_paths=cov_files)
            print(f"\n=== COUVERTURE ({total_run} tests) ===", flush=True)
            _format_coverage_summary(final_cov, show_missing=not args.no_missing)
    print(f"TEMPS TESTS : {time.perf_counter() - t_start:.2f}s", flush=True)


if __name__ == "__main__":
    main()
