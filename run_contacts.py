# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module run_contacts.py."""

import argparse
import os
import sys
from typing import List, Optional

ROOT_DIR: str = os.path.dirname(os.path.abspath(__file__))
SRC_DIR: str = os.path.join(ROOT_DIR, "src")
for _p in (ROOT_DIR, SRC_DIR):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

from contact_normalizer.clean_exporter import CleanContactsExporter  # noqa: E402
from contact_normalizer.config_manager import ContactsConfig  # noqa: E402
from contact_normalizer.pipeline_runner import ContactsPipelineRunner  # noqa: E402


def main(argv: Optional[List[str]] = None) -> int:
    """Point d'entrée CLI pour l'extraction, la fusion et l'export nettoyé."""
    parser = argparse.ArgumentParser(
        description="Extraction, anonymisation et export propre des contacts."
    )
    parser.add_argument("--config", "-c", default="config.ini")
    parser.add_argument("--export-clean", action="store_true")
    args, _ = parser.parse_known_args(argv)

    config = ContactsConfig(args.config)
    ContactsPipelineRunner(config).run_all()

    if args.export_clean:
        count, csv_p, vcf_p = CleanContactsExporter(config=config).export_all()
        print(f"[EXPORT PROPRE] {count} fiche(s) -> '{csv_p}' & '{vcf_p}'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
