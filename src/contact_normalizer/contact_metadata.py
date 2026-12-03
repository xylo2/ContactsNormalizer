# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module contact_metadata.py."""

import csv
import os
import re
from typing import Dict, List, Set, Tuple
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.text_utils import ContactTextUtils
from contact_normalizer.vcard_reader import VCardContactsReader


class ContactsMetadataLoader:
    """
    Parcourt les carnets CSV et vCard pour indexation des noms de famille
    et des premières adresses e-mail associées à chaque contact.
    """

    def __init__(self, config: ContactsConfig) -> None:
        """Initialise les index de métadonnées contacts."""
        self.config: ContactsConfig = config
        self.known_last_names_norm: Set[str] = set()
        self.name_to_last_name: Dict[str, str] = {}
        self.name_to_first_email: Dict[str, str] = {}

    def clean_label_text(self, raw_label: str) -> str:
        """Retire les mentions de fournisseurs et abrège les lieux géographiques."""
        without_provider: str = ContactTextUtils.strip_provider_suffix(
            raw_label, self.config.ignored_domains
        )
        return ContactTextUtils.abbreviate_locations_in_text(
            without_provider, self.config.all_excluded_locations_norm
        )

    @staticmethod
    def extract_row_identity(row: Dict[str, str]) -> Tuple[str, str, str]:
        """Extrait le prénom, le nom de famille et le nom complet d'une ligne."""
        raw_first: str = (row.get("First Name") or row.get("Given Name") or row.get("Prénom") or "").strip()
        raw_middle: str = (row.get("Middle Name") or row.get("Additional Name") or row.get("Deuxième prénom") or "").strip()
        first_name: str = f"{raw_first}-{raw_middle}" if (raw_first and raw_middle) else (raw_first or raw_middle)
        last_name: str = (row.get("Last Name") or row.get("Family Name") or row.get("Nom de famille") or row.get("Nom") or "").strip()
        full_name: str = f"{first_name} {last_name}".strip()
        if not full_name:
            full_name = (row.get("Name") or row.get("Nom complet") or "").strip()
            if full_name and " " in full_name and not last_name:
                p_first, p_last = full_name.split(" ", 1)
                first_name, last_name = p_first.strip(), p_last.strip()
        return first_name, last_name, full_name
    def extract_first_email(self, row: Dict[str, str], fieldnames: List[str]) -> str:
        """Récupère la première adresse e-mail renseignée pour un contact."""
        for col in fieldnames:
            lower_col: str = col.lower()
            if "mail" in lower_col and "type" not in lower_col and "label" not in lower_col:
                raw_val: str = (row.get(col) or "").strip()
                if raw_val:
                    first_val: str = next(iter(raw_val.split(":::")), "").strip()
                    if first_val:
                        return first_val.lower() if self.config.lowercase_emails else first_val
        return ""

    @staticmethod
    def detect_csv_delimiter(sample: str) -> str:
        """Détecte automatiquement si le CSV utilise ',' ou ';'."""
        first_line: str = next(iter(sample.splitlines()), "")
        return ";" if first_line.count(";") > first_line.count(",") else ","

    def register_row(self, row: Dict[str, str], fieldnames: List[str]) -> None:
        """Enregistre le nom de famille et le premier e-mail d'une fiche contact."""
        _, last_name, full_name = self.extract_row_identity(row)
        if not full_name:
            return
        cleaned_full: str = self.clean_label_text(full_name)
        base_name, _, is_rfc = ContactTextUtils.clean_display_name(cleaned_full)
        if not is_rfc and last_name:
            clean_last, _, _ = ContactTextUtils.clean_display_name(self.clean_label_text(last_name))
            if clean_last and ContactTextUtils.normalize_text(clean_last) not in self.config.all_excluded_locations_norm:
                self.known_last_names_norm.add(ContactTextUtils.normalize_text(clean_last))
                for part in re.split(r"[\s\-]+", clean_last):
                    if len(part) >= 2:
                        self.known_last_names_norm.add(ContactTextUtils.normalize_text(part))
                if base_name not in self.name_to_last_name:
                    self.name_to_last_name[base_name] = clean_last

        first_email: str = self.extract_first_email(row, fieldnames)
        if first_email:
            self.name_to_first_email.setdefault(cleaned_full, first_email)
            self.name_to_first_email.setdefault(base_name, first_email)

    def load_all(self) -> None:
        """Parcourt tous les fichiers CSV et vCard pour mémoriser noms et e-mails."""
        vcf_reader = VCardContactsReader(config=self.config)
        for contact_path in self.config.get_csv_files():
            if not os.path.exists(contact_path):
                continue
            if contact_path.lower().endswith(".vcf"):
                for row in vcf_reader.parse_file_rows(contact_path):
                    self.register_row(row, list(row.keys()))
                continue
            with open(contact_path, mode="r", encoding=self.config.encoding, newline="") as f:
                sample: str = f.read(4096)
                f.seek(0)
                reader: csv.DictReader = csv.DictReader(f, delimiter=self.detect_csv_delimiter(sample))
                if not reader.fieldnames:
                    continue
                fieldnames: List[str] = list(reader.fieldnames)
                for row in reader:
                    self.register_row(row, fieldnames)
