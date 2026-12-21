# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module source_records_index.py."""

from typing import Any, Dict, List, Tuple
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.csv_reader import GoogleContactsReader
from contact_normalizer.text_utils import ContactTextUtils
from contact_normalizer.vcard_reader import VCardContactsReader


class SourceRecordsIndex:
    """
    Collecte les paires (coordonnée, nom complet) et les métadonnées riches
    (société, fonction, anniversaire, adresse, notes, site) depuis les CSV et vCard.
    """

    RICH_COLS: Dict[str, Tuple[str, ...]] = {
        "org_name": (
            "organization name",
            "organization 1 - name",
            "company",
            "société",
            "entreprise",
            "organisation",
        ),
        "title": (
            "organization 1 - title",
            "title",
            "job title",
            "fonction",
            "poste",
        ),
        "birthday": ("birthday", "date de naissance", "anniversaire"),
        "address": (
            "address 1 - formatted",
            "address",
            "adresse",
            "adresse personnelle",
        ),
        "notes": ("notes", "note", "commentaires"),
        "website": ("website 1 - value", "website", "url", "page web", "site web"),
    }

    def __init__(self, config: ContactsConfig) -> None:
        """Initialise l'indexeur de sources avec la configuration active."""
        self.config: ContactsConfig = config
        self._csv_reader: GoogleContactsReader = GoogleContactsReader(config)

    def iter_all_source_rows(self) -> List[Dict[str, str]]:
        """Lit toutes les lignes normalisées des CSV et vCard sources."""
        vcf_reader = VCardContactsReader(self.config)
        rows: List[Dict[str, str]] = list()
        for f_path in self.config.get_csv_files():
            if f_path.lower().endswith(".vcf"):
                rows.extend(vcf_reader.parse_file_rows(f_path))
            else:
                rows.extend(self._csv_reader.iter_csv_rows(f_path))
        return rows

    @classmethod
    def extract_row_rich_meta(cls, row: Dict[str, str]) -> Dict[str, str]:
        """Extrait les champs complémentaires (BDAY, ADR, NOTE, ORG, TITLE, URL)."""
        meta: Dict[str, str] = {k: "" for k in cls.RICH_COLS}
        for col_k, col_v in row.items():
            if not col_k or not col_v or not col_v.strip():
                continue
            low_k: str = col_k.strip().lower()
            for field_name, aliases in cls.RICH_COLS.items():
                if low_k in aliases and not meta[field_name]:
                    meta[field_name] = col_v.strip()
        return meta

    @staticmethod
    def merge_rich_meta(target: Dict[str, Any], meta: Dict[str, str]) -> None:
        """Fusionne les métadonnées riches sans écraser ni dupliquer."""
        for key in ("org_name", "title", "birthday", "address", "website"):
            val: str = meta.get(key, "").strip()
            if val and not target.get(key):
                target[key] = val
        note_val: str = meta.get("notes", "").strip()
        if note_val:
            existing: str = str(target.get("notes") or "").strip()
            if not existing:
                target["notes"] = note_val
            elif note_val not in existing:
                target["notes"] = f"{existing} | {note_val}"

    def collect_index(
        self,
    ) -> Tuple[List[Tuple[str, str]], Dict[str, Dict[str, str]]]:
        """Construit les paires (coord, nom) et l'index des métadonnées riches."""
        all_pairs: List[Tuple[str, str]] = list()
        meta_by_key: Dict[str, Dict[str, str]] = {}
        for row in self.iter_all_source_rows():
            emails, phones = self._csv_reader.extract_coordinates(row)
            full_name: str = self._csv_reader.extract_full_name(row, emails)
            if not full_name or self.config.is_contact_excluded("", label=full_name):
                continue
            row_meta: Dict[str, str] = self.extract_row_rich_meta(row)
            if not row_meta["org_name"] and ContactTextUtils.is_non_person_entity(
                full_name,
                "",
                self.config.entity_prefixes,
                self.config.company_keywords,
                self.config.known_first_names,
            ):
                row_meta["org_name"] = full_name
            norm_fn: str = SharedCoreUtils.normalize_compact_text(full_name)
            if norm_fn:
                self.merge_rich_meta(meta_by_key.setdefault(norm_fn, {}), row_meta)
            for coord in emails + phones:
                if self.config.is_contact_excluded(coord, label=full_name):
                    continue
                all_pairs.append((coord, full_name))
                norm_c: str = SharedCoreUtils.normalize_identifier(coord)
                if norm_c:
                    self.merge_rich_meta(meta_by_key.setdefault(norm_c, {}), row_meta)
        return all_pairs, meta_by_key
