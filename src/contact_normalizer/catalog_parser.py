# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Parsing CSV/vCard et normalisation d'identités pour les carnets de contacts."""

import csv
import os
import re
from typing import Any, Dict, List, Set
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.csv_reader import GoogleContactsReader
from contact_normalizer.text_utils import ContactTextUtils
from contact_normalizer.vcard_reader import VCardContactsReader

CONTACT_HEADER_HINTS: Set[str] = {
    "first name",
    "given name",
    "prénom",
    "prenom",
    "last name",
    "family name",
    "nom de famille",
    "nom",
    "name",
    "full name",
    "display name",
    "nom complet",
    "e-mail 1 - value",
    "email",
    "mail",
    "phone 1 - value",
    "téléphone",
    "telephone",
}


def normalize_phone_identifier(raw_phone: str) -> str:
    """Normalise un numéro de téléphone (espaces, tirets et +33 -> 0)."""
    cleaned: str = re.sub(r"[\s\u00a0\u202f.\-()]+", "", raw_phone.lstrip("* ").strip())
    norm: str = SharedCoreUtils.normalize_phone_identifier(cleaned)
    return norm if norm else cleaned


def build_person_initial_alias(
    first_name: str, last_name: str, fallback: str = ""
) -> str:
    """Construit un alias anonymisé 'Prénom N.' avec gestion des particules."""
    fn: str = re.sub(r"[\s\u00a0\u202f]+", " ", first_name).strip()
    ln: str = re.sub(r"[\s\u00a0\u202f]+", " ", last_name).strip()
    if fn and ln:
        initials: str = ContactTextUtils.format_initials(ln, space_separated=True)
        return f"{fn} {initials}"
    tokens: List[str] = [
        t for t in re.split(r"[\s\u00a0\u202f]+", fallback.strip()) if t
    ]
    if len(tokens) >= 2:
        split_idx: int = len(tokens) - 1
        while (
            split_idx > 1
            and tokens[split_idx - 1].lower().rstrip("'\u2019")
            in ContactTextUtils.NAME_PARTICLES
        ):
            split_idx -= 1
        head: str = " ".join(tokens[:split_idx])
        tail_raw: str = " ".join(tokens[split_idx:])
        tail: str = ContactTextUtils.format_initials(tail_raw, space_separated=True)
        return f"{head} {tail}"
    return fallback.strip()


def is_phone_or_email_col(col_name: str) -> bool:
    """Vérifie si une colonne CSV contient un téléphone ou un e-mail."""
    return GoogleContactsReader.is_coordinate_column(col_name)


def record_mapping_entry(
    mapping_data: Dict[str, Any], key: str, alias: str, real_name: str, source_tag: str
) -> None:
    """Enregistre une clé dans mapping_data avec la liste de ses fichiers sources."""
    existing = mapping_data.get(key)
    sources: List[str] = (
        list(existing.get("sources", [])) if isinstance(existing, dict) else []
    )
    if source_tag and source_tag not in sources:
        sources.append(source_tag)
    mapping_data[key] = {"alias": alias, "real_name": real_name, "sources": sources}


def _record_csv_row(
    row: Dict[str, str], mapping_data: Dict[str, Any], src_tag: str
) -> None:
    """Extrait l'identité et les coordonnées d'une ligne CSV dans mapping_data."""
    fn: str = (
        row.get("First Name") or row.get("Given Name") or row.get("Prénom") or ""
    ).strip()
    ln: str = (
        row.get("Last Name")
        or row.get("Family Name")
        or row.get("Nom de famille")
        or row.get("Nom")
        or ""
    ).strip()
    full_name: str = (
        f"{fn} {ln}".strip()
        or (
            row.get("Name")
            or row.get("Full Name")
            or row.get("Display Name")
            or row.get("Nom complet")
            or ""
        ).strip()
    )
    if not full_name:
        return
    alias: str = build_person_initial_alias(fn, ln, fallback=full_name)
    record_mapping_entry(mapping_data, full_name, alias, full_name, src_tag)
    emails, phones = GoogleContactsReader.iter_row_coordinates(row)
    for mail_val in emails:
        record_mapping_entry(mapping_data, mail_val.lower(), alias, full_name, src_tag)
    for phone_val in phones:
        norm_p: str = normalize_phone_identifier(phone_val)
        if norm_p:
            record_mapping_entry(mapping_data, norm_p, alias, full_name, src_tag)


def parse_catalog_file_to_mapping(
    source_file: str, ini_path: str, mapping_data: Dict[str, Any]
) -> None:
    """Extrait les identités et coordonnées d'un CSV ou vCard dans mapping_data."""
    src_tag: str = os.path.normpath(os.path.abspath(source_file))
    if source_file.lower().endswith(".csv"):
        with open(source_file, "r", encoding="utf-8-sig", newline="") as f_csv:
            sample: str = f_csv.read(4096)
            f_csv.seek(0)
            delim: str = GoogleContactsReader.detect_csv_delimiter(sample)
            for row in csv.DictReader(f_csv, delimiter=delim):
                _record_csv_row(row, mapping_data, src_tag)
    elif source_file.lower().endswith(".vcf"):
        for ident, full_name in VCardContactsReader(
            ContactsConfig(ini_path)
        ).parse_file(source_file):
            alias = build_person_initial_alias("", "", fallback=full_name)
            record_mapping_entry(mapping_data, full_name, alias, full_name, src_tag)
            clean_id: str = ident.lstrip("* ").strip()
            norm_v: str = (
                normalize_phone_identifier(clean_id)
                if "@" not in clean_id
                else clean_id.lower()
            )
            if norm_v:
                record_mapping_entry(mapping_data, norm_v, alias, full_name, src_tag)
