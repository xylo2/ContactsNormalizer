# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module run_contacts.py."""

import argparse
import configparser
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


def _resolve_sources_dir(ini_path: str) -> str:
    """Résout le dossier sources_dir depuis config.ini."""
    abs_ini: str = os.path.abspath(ini_path)
    base_dir: str = os.path.dirname(abs_ini)
    parser = configparser.ConfigParser()
    if os.path.isfile(abs_ini):
        parser.read(abs_ini, encoding="utf-8")
    rel_src: str = parser.get(
        "paths", "sources_dir", fallback="input_documents"
    ).strip()
    return os.path.abspath(os.path.join(base_dir, rel_src))
def _run_optional_doc_anonymizer_sync(
    config: Any, ini_path: str
) -> None:
    """Exécute le pré-scan et la fusion si doc_anonymizer est installé."""
    try:
        prescan_mod = importlib.import_module("doc_anonymizer.chat_prescanner")
        merger_mod = importlib.import_module("doc_anonymizer.contact_merger")
    except ModuleNotFoundError:
        return

    final_file: str = getattr(config, "final_contacts_file", "") or getattr(
        config, "inverted_output_file", ""
    )
    if not final_file:
        return

    out_dir: str = os.path.dirname(os.path.abspath(final_file))
    disc_chats: str = os.path.join(out_dir, "discovered_chat_contacts.txt")
    disc_emails: str = os.path.join(out_dir, "discovered_email_contacts.txt")
    sources_dir: str = _resolve_sources_dir(ini_path)
    first_names = getattr(config, "known_first_names", set())

    prescanner = prescan_mod.ChatContactPrescanner(
        sources_dir=sources_dir,
        discovered_chats_file=disc_chats,
        discovered_emails_file=disc_emails,
        contacts_file=final_file,
        known_first_names=first_names,
    )
    pre_chats, pre_emails = prescanner.prescan_sources()
    if pre_chats > 0 or pre_emails > 0:
        print(f"[PRÉ-SCAN] +{pre_chats} chat(s), +{pre_emails} mail(s).")

    merger = merger_mod.ContactCatalogMerger(
        contacts_file=final_file,
        discovered_chats_file=disc_chats,
        discovered_emails_file=disc_emails,
        known_first_names=first_names,
    )
    added, total = merger.merge_all()
    if added > 0:
        print(f"[FUSION] +{added} contact(s) (total : {total}).")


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

    if ret_code == 0:
        _run_optional_doc_anonymizer_sync(config=config, ini_path=args.config)
        if args.export_clean:
            from contact_normalizer.clean_exporter import CleanContactsExporter

            count, csv_p, vcf_p = CleanContactsExporter(config=config).export_all()
            print(f"[EXPORT PROPRE] {count} fiche(s) -> '{csv_p}' & '{vcf_p}'.")
    return ret_code


if __name__ == "__main__":
    sys.exit(main())
