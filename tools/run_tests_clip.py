# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Exécute la suite de tests, vérifie les règles et génère les rapports."""

import argparse
import os
import subprocess
import sys
from typing import List, Optional

ROOT_DIR: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)


def _auto_fix_urls_and_svg() -> None:
    """Nettoie les URLs fragmentées et fichiers temporaires avant les tests."""
    from tools.fix_docs_and_svg_urls import (
        cleanup_temp_files,
        fix_markdown_docs,
        fix_svg_namespace,
    )

    fix_svg_namespace(ROOT_DIR)
    fix_markdown_docs(ROOT_DIR)
    cleanup_temp_files(ROOT_DIR)


def _check_code_rules() -> int:
    """Corrige automatiquement SPDX/docstrings puis vérifie la conformité."""
    from tools.check_code_rules import main as check_rules_main

    return check_rules_main(["--fix"])


def _copy_to_clipboard(text: str) -> bool:
    """Copie le rapport synthétique dans le presse-papiers système."""
    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        root.clipboard_clear()
        root.clipboard_append(text)
        root.update()
        root.destroy()
        return True
    except Exception:
        return False


def _write_optional_file(target_path: str, content: str) -> None:
    """Écrit un fichier rapport si un chemin a été fourni en argument."""
    if not target_path:
        return
    parent: str = os.path.dirname(os.path.abspath(target_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(target_path, "w", encoding="utf-8", newline="\n") as f_out:
        f_out.write(content)
def extract_coverage_section(stdout_text: str) -> str:
    """Extrait le bilan de couverture et les modules sous 100 %."""
    lines: List[str] = []
    in_cov: bool = False
    for raw in stdout_text.splitlines():
        line: str = raw.strip()
        if line.startswith("=== COUVERTURE"):
            in_cov = True
            lines.append(line)
            continue
        if in_cov:
            if line.startswith("TEMPS TESTS"):
                lines.append(line)
                break
            if "COUVERTURE GLOBALE" in line or "%" in line or line.startswith("- "):
                if "| 100.0% |" not in line:
                    lines.append(line)
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    """Point d'entrée CLI compatible watch_clipboard et AnonVault."""
    parser = argparse.ArgumentParser(description="Exécute les tests et génère le bilan.")
    parser.add_argument("--module", "-m", default="", help="Module unittest ciblé")
    parser.add_argument("--no-missing", action="store_true")
    parser.add_argument("--no-clipboard", action="store_true")
    parser.add_argument("--fast", action="store_true")
    parser.add_argument("--report-file", default="")
    parser.add_argument("--coverage-file", default="")
    parser.add_argument("-j", "--workers", type=int, default=min(4, os.cpu_count() or 2))
    args, _ = parser.parse_known_args(argv)

    _auto_fix_urls_and_svg()
    if _check_code_rules() != 0:
        return 1

    if args.module:
        cmd: List[str] = [sys.executable, "-m", "unittest", "-v", args.module]
    else:
        cmd = [sys.executable, os.path.join(ROOT_DIR, "tests", "run_all_tests.py")]
        cmd.extend(["-j", str(args.workers)])
        if args.no_missing:
            cmd.append("--no-missing")

    proc = subprocess.run(cmd, cwd=ROOT_DIR, capture_output=True, text=True)
    full_out: str = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    print(full_out, flush=True)

    cov_summary: str = "" if args.module else extract_coverage_section(full_out)
    clip_text: str = cov_summary if cov_summary else full_out[-3500:]
    _write_optional_file(args.report_file, clip_text)
    _write_optional_file(args.coverage_file, cov_summary)
    if not args.no_clipboard and _copy_to_clipboard(clip_text):
        print("[PRESSE-PAPIERS] Bilan des tests copié.", flush=True)
    return int(proc.returncode)


if __name__ == "__main__":
    raise SystemExit(main())
