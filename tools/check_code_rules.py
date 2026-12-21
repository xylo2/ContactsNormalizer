# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Vérifie et corrige les règles de qualité du dépôt (SPDX, docstrings, backticks)."""

import argparse
import ast
import os
from typing import List, Optional

ROOT_DIR: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPDX_HEADER: str = (
    "# SPDX-License-Identifier: GPL-3.0-or-later\n"
    "# Copyright (C) 2026 Utilisateur_A\n"
)

def _iter_python_files(root_dir: str) -> List[str]:
    """Liste les fichiers Python du projet hors environnements virtuels."""
    targets: List[str] = []
    for dirpath, dirnames, filenames in os.walk(root_dir):
        dirnames[:] = [
            d
            for d in dirnames
            if d not in {".git", ".venv", "venv", "__pycache__", "build", "dist"}
        ]
        for fname in sorted(filenames):
            if fname.endswith(".py") and fname != "__init__.py":
                targets.append(os.path.join(dirpath, fname))
    return sorted(targets)

def _auto_insert_missing_docstrings(fpath: str) -> bool:
    """Insère automatiquement l'en-tête SPDX et la docstring de module manquants."""
    with open(fpath, "r", encoding="utf-8", errors="replace") as f_in:
        src: str = f_in.read()
    try:
        tree = ast.parse(src, filename=fpath)
    except SyntaxError:
        return False

    has_spdx: bool = "SPDX-License-Identifier:" in src[:240]
    has_doc: bool = bool(ast.get_docstring(tree))
    if has_spdx and has_doc:
        return False

    lines: List[str] = src.splitlines()
    idx: int = 0
    if lines and lines[0].startswith("#!"):
        idx = 1
    while idx < len(lines) and (
        lines[idx].startswith("#") or not lines[idx].strip()
    ):
        idx += 1

    header_block: str = "" if has_spdx else f"{SPDX_HEADER}\n"
    mod_name: str = os.path.basename(fpath)
    doc_block: str = "" if has_doc else f'"""Module {mod_name}."""\n\n'
    prefix: str = "\n".join(lines[:idx])
    body: str = "\n".join(lines[idx:])
    new_src: str = (
        f"{prefix}\n{header_block}{doc_block}{body}".lstrip("\n") + "\n"
    )
    with open(fpath, "w", encoding="utf-8", newline="\n") as f_out:
        f_out.write(new_src)
    return True

def check_file(fpath: str, check_docstrings: bool = True) -> List[str]:
    """Contrôle un fichier Python individuel et retourne les anomalies."""
    try:
        rel: str = os.path.relpath(fpath, ROOT_DIR)
    except ValueError:
        rel = os.path.abspath(fpath)
    errs: List[str] = []
    with open(fpath, "r", encoding="utf-8", errors="replace") as f_in:
        src: str = f_in.read()
    if "SPDX-License-Identifier:" not in src[:240]:
        errs.append(f"{rel}: en-tête SPDX manquant")
    if (chr(96) * 3) in src:
        errs.append(f"{rel}: triple backtick littéral interdit")
    try:
        tree = ast.parse(src, filename=rel)
        if check_docstrings and not ast.get_docstring(tree):
            errs.append(f"{rel}: docstring de module manquante")
    except SyntaxError as exc:
        errs.append(f"{rel}: erreur de syntaxe ({exc})")
    return errs

def main(argv: Optional[List[str]] = None) -> int:
    """Contrôle les règles de qualité (avec --fix optionnel)."""
    parser = argparse.ArgumentParser(description="Vérifie les règles de code.")
    parser.add_argument("--fix", action="store_true")
    args, _ = parser.parse_known_args(argv)

    errors: List[str] = []
    for fpath in _iter_python_files(ROOT_DIR):
        if args.fix:
            _auto_insert_missing_docstrings(fpath)
        errors.extend(check_file(fpath, check_docstrings=True))
    if errors:
        print("=== [RÈGLES CODE] Non-conformités détectées ===")
        for err in errors:
            print(f" - {err}")
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
