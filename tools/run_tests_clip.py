# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Point d'entrée du lanceur de tests déléguant à tests_runner."""

import os
import sys

ROOT_DIR: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCAL_TESTS_RUNNER: str = os.path.join(os.path.dirname(ROOT_DIR), "TestsRunner", "src")
if os.path.isdir(LOCAL_TESTS_RUNNER) and LOCAL_TESTS_RUNNER not in sys.path:
    sys.path.insert(0, LOCAL_TESTS_RUNNER)

from tests_runner import run_cli  # noqa: E402


def main() -> int:
    """Exécute le lanceur de tests unifié sur la racine du projet."""
    return run_cli(project_root=ROOT_DIR, argv=sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
