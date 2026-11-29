# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module run_contacts.py."""

import argparse
import importlib
import os
import sys
from typing import Any, List, Optional, Tuple

ROOT_DIR: str = os.path.dirname(os.path.abspath(__file__))
SRC_DIR: str = os.path.join(ROOT_DIR, "src")
for _p in (ROOT_DIR, SRC_DIR):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)


def _load_contacts_backend() -> Tuple[Any, Any]:
    """Importe contact_normalizer (venv ou dépôt voisin) avec repli local."""
    sibling_src: str = os.path.join(
        os.path.dirname(ROOT_DIR), "contact-normalizer", "src"
    )
    if os.path.isdir(sibling_src) and sibling_src not in sys.path:
        sys.path.insert(0, sibling_src)

    candidates: List[str] = ["contact_normalizer", "google_contacts_parser"]
    for pkg_name in candidates:
        try:
            cfg_mod = importlib.import_module(f"{pkg_name}.config_manager")
            run_mod = importlib.import_module(f"{pkg_name}.pipeline_runner")
            cfg_cls = next(
                getattr(cfg_mod, attr)
                for attr in dir(cfg_mod)
                if attr.endswith("Config") and not attr.startswith("_")
            )
            run_cls = next(
                getattr(run_mod, attr)
                for attr in dir(run_mod)
                if attr.endswith("PipelineRunner") and not attr.startswith("_")
            )
            return cfg_cls, run_cls
        except (ModuleNotFoundError, StopIteration):
            continue
    raise ModuleNotFoundError("Paquet contact_normalizer introuvable.")


def main(argv: Optional[List[str]] = None) -> int:
    """Point d'entrée CLI pour l'extraction, la fusion et l'export nettoyé."""
    parser = argparse.ArgumentParser(
        description="Extraction, anonymisation et export propre des contacts."
    )
    parser.add_argument("--config", "-c", default="config.ini")
    parser.add_argument("--export-clean", action="store_true")
    args, _ = parser.parse_known_args(argv)

    cfg_cls, run_cls = _load_contacts_backend()
    config = cfg_cls(args.config)
    raw_ret = run_cls(config).run_all()
    ret_code: int = 0 if raw_ret is None else int(raw_ret)

    if ret_code == 0 and args.export_clean:
        from contact_normalizer.clean_exporter import CleanContactsExporter

        count, csv_p, vcf_p = CleanContactsExporter(config=config).export_all()
        print(f"[EXPORT PROPRE] {count} fiche(s) -> '{csv_p}' & '{vcf_p}'.")
    return ret_code


if __name__ == "__main__":
    sys.exit(main())
