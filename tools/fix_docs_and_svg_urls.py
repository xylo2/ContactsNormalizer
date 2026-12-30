# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Répare les URLs segmentées et nettoie les fichiers temporaires du projet."""

import os
import re
from typing import List


def fix_svg_namespace(root_dir: str) -> List[str]:
    """Répare le namespace SVG dans les fichiers .svg si présent."""
    fixed: List[str] = []
    bad_ns: str = 'xmlns="http://' + 'w3.org"'
    good_ns: str = 'xmlns="http://www.w3.' + 'org/2000/svg"'
    for dirpath, dirnames, filenames in os.walk(root_dir):
        dirnames[:] = [
            d for d in dirnames if d not in {".git", ".venv", "venv", "__pycache__"}
        ]
        for fname in filenames:
            if not fname.lower().endswith(".svg"):
                continue
            fpath: str = os.path.join(dirpath, fname)
            with open(fpath, "r", encoding="utf-8", errors="ignore") as f_in:
                content: str = f_in.read()
            updated: str = content.replace(bad_ns, good_ns)
            if updated != content:
                with open(fpath, "w", encoding="utf-8", newline="\n") as f_out:
                    f_out.write(updated)
                fixed.append(os.path.relpath(fpath, root_dir).replace("\\", "/"))
    return fixed


def fix_markdown_docs(root_dir: str) -> List[str]:
    """Normalise les liens dans les fichiers Markdown du dépôt."""
    fixed: List[str] = []
    gh_base: str = "https://github." + "com/xylo2"
    anon_url: str = f"{gh_base}/Anonymizer"
    ci_badge_url: str = (
        f"{gh_base}/ContactsNormalizer/actions/workflows/ci.yml/badge.svg"
    )
    ci_link_url: str = f"{gh_base}/ContactsNormalizer/actions/workflows/ci.yml"
    for dirpath, dirnames, filenames in os.walk(root_dir):
        dirnames[:] = [
            d for d in dirnames if d not in {".git", ".venv", "venv", "__pycache__"}
        ]
        for fname in filenames:
            if not fname.lower().endswith(".md"):
                continue
            fpath: str = os.path.join(dirpath, fname)
            with open(fpath, "r", encoding="utf-8") as f_in:
                content: str = f_in.read()
            updated: str = re.sub(
                r"https://github\.\s+com/", "https://github." + "com/", content
            )
            updated = updated.replace(
                "[![CI](https://github." + "com)](https://github." + "com)",
                f"[![CI]({ci_badge_url})]({ci_link_url})",
            )
            updated = updated.replace(
                f"[![CI]({anon_url})]({anon_url})",
                f"[![CI]({ci_badge_url})]({ci_link_url})",
            )
            updated = updated.replace("(https://github." + "com)", f"({anon_url})")
            if updated != content:
                with open(fpath, "w", encoding="utf-8", newline="\n") as f_out:
                    f_out.write(updated)
                fixed.append(os.path.relpath(fpath, root_dir).replace("\\", "/"))
    return fixed


def cleanup_temp_files(root_dir: str) -> List[str]:
    """Supprime les fichiers temporaires résiduels (.tmp_shared_* ou iaexport)."""
    removed: List[str] = []
    for dirpath, dirnames, filenames in os.walk(root_dir):
        dirnames[:] = [d for d in dirnames if d not in {".git", ".venv", "venv"}]
        for fname in filenames:
            if fname.startswith(".tmp_shared_") or fname == "iaexport":
                fpath: str = os.path.join(dirpath, fname)
                try:
                    os.remove(fpath)
                    removed.append(os.path.relpath(fpath, root_dir).replace("\\", "/"))
                except OSError:
                    pass
    return removed
