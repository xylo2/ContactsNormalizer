# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module csv_reader.py."""

import csv
import os
import re
from typing import Dict, Iterator, List, Optional, Set, Tuple
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.email_identity_parser import EmailIdentityParser
from contact_normalizer.identity_resolver import ContactIdentityResolver


class GoogleContactsReader:
    """
    Lit et normalise les exports CSV de contacts (Google Contacts, Outlook,
    etc.) afin d'en extraire des paires uniques (coordonnée, nom complet).
    """

    FIRST_NAME_COLUMNS: Tuple[str, ...] = (
        "first name",
        "given name",
        "prénom",
        "prenom",
    )
    MIDDLE_NAME_COLUMNS: Tuple[str, ...] = (
        "middle name",
        "additional name",
        "second prénom",
        "deuxième prénom",
    )
    LAST_NAME_COLUMNS: Tuple[str, ...] = (
        "last name",
        "family name",
        "nom de famille",
        "nom",
    )
    FULL_NAME_COLUMNS: Tuple[str, ...] = (
        "name",
        "full name",
        "display name",
        "nom complet",
    )
    ORGANIZATION_COLUMNS: Tuple[str, ...] = (
        "organization name",
        "organization 1 - name",
        "company",
        "société",
        "entreprise",
        "organisation",
    )
    EXCLUDED_COLUMN_HINTS: Tuple[str, ...] = (
        "type",
        "label",
        "étiquette",
        "etiquette",
        "note",
        "address",
        "adresse",
    )

    def __init__(self, config: ContactsConfig) -> None:
        """Initialise le lecteur avec les paramètres de configuration."""
        self.config: ContactsConfig = config
        self._resolver: ContactIdentityResolver = ContactIdentityResolver(config)
        self.known_first_names: Set[str] = self._resolver.known_first_names

    @staticmethod
    def _clean_text(value: Optional[str]) -> str:
        """Nettoie les espaces insécables, BOM et espaces multiples."""
        if not value:
            return ""
        cleaned: str = value.replace("\u00a0", " ").replace("\ufeff", "")
        return re.sub(r"\s+", " ", cleaned).strip()

    @staticmethod
    def detect_csv_delimiter(sample: str) -> str:
        """Détecte automatiquement le séparateur CSV (',' ou ';')."""
        first_line: str = next(iter(sample.splitlines()), "")
        return ";" if first_line.count(";") > first_line.count(",") else ","

    @classmethod
    def is_coordinate_column(cls, col_name: str) -> bool:
        """Vérifie si une colonne CSV contient un téléphone ou un e-mail."""
        low: str = (col_name or "").strip().lower()
        if not low or any(ex in low for ex in cls.EXCLUDED_COLUMN_HINTS):
            return False
        return any(
            tag in low
            for tag in ("phone", "tél", "telephone", "mail", "e-mail", "courriel")
        )

    @classmethod
    def iter_row_coordinates(cls, row: Dict[str, str]) -> Tuple[List[str], List[str]]:
        """Extrait et sépare les e-mails et téléphones bruts d'une ligne CSV."""
        emails: List[str] = list()
        phones: List[str] = list()
        for col_name, raw_val in row.items():
            if not raw_val or not cls.is_coordinate_column(col_name):
                continue
            low_col: str = col_name.strip().lower()
            is_mail_col: bool = any(
                tag in low_col for tag in ("mail", "e-mail", "courriel")
            )
            for item in raw_val.split(":::"):
                clean_item: str = cls._clean_text(item).lstrip("* ").strip()
                if not clean_item:
                    continue
                if "@" in clean_item or is_mail_col:
                    emails.append(clean_item)
                else:
                    phones.append(clean_item)
        return emails, phones

    def _get_first_non_empty(
        self, row: Dict[str, str], candidate_cols: Tuple[str, ...]
    ) -> str:
        """Retourne la première valeur non vide parmi les colonnes candidates."""
        for col_key, col_val in row.items():
            if col_key and col_key.strip().lower() in candidate_cols:
                cleaned: str = self._clean_text(col_val)
                if cleaned:
                    return cleaned
        return ""

    def _sanitize_name_part(self, raw_part: str) -> str:
        """Nettoie un segment de nom et rejette les valeurs non alphabétiques."""
        return self._resolver.sanitize_name_part(raw_part)

    @staticmethod
    def _strip_glued_trailing_initial(raw_name: str) -> str:
        """Supprime une initiale collée en fin de prénom (ex. 'SophieD')."""
        return ContactIdentityResolver.strip_glued_trailing_initial(raw_name)

    def _extract_identity_from_email(
        self, emails: List[str]
    ) -> Optional[Tuple[str, str]]:
        """Tente de déduire (Prénom, Nom) depuis le préfixe d'un e-mail."""
        return EmailIdentityParser.extract_identity_pair_from_emails(
            emails, self.known_first_names
        )

    def extract_full_name(self, row: Dict[str, str], emails: List[str]) -> str:
        """Reconstruit le nom complet ou l'organisation depuis une ligne."""
        return self._resolver.extract_full_name(
            first_raw=self._get_first_non_empty(row, self.FIRST_NAME_COLUMNS),
            middle_raw=self._get_first_non_empty(row, self.MIDDLE_NAME_COLUMNS),
            last_raw=self._get_first_non_empty(row, self.LAST_NAME_COLUMNS),
            full_raw=self._get_first_non_empty(row, self.FULL_NAME_COLUMNS),
            org_raw=self._get_first_non_empty(row, self.ORGANIZATION_COLUMNS),
            emails=emails,
        )

    def extract_coordinates(self, row: Dict[str, str]) -> Tuple[List[str], List[str]]:
        """Extrait et normalise les e-mails et téléphones d'une ligne."""
        raw_emails, raw_phones = self.iter_row_coordinates(row)
        emails: List[str] = list()
        for mail_val in raw_emails:
            clean_mail: str = SharedCoreUtils.normalize_email_alias(
                mail_val, lowercase=self.config.lowercase_emails
            )
            if clean_mail:
                emails.append(clean_mail)
        phones: List[str] = list()
        for phone_val in raw_phones:
            clean_phone: str = (
                re.sub(r"\s+", "", phone_val)
                if self.config.clean_phone_spaces
                else phone_val
            )
            if clean_phone:
                phones.append(clean_phone)
        return emails, phones

    def iter_csv_rows(self, csv_path: str) -> Iterator[Dict[str, str]]:
        """Itère sur les lignes non vides d'un fichier CSV avec délimiteur auto."""
        if not os.path.exists(csv_path):
            return
        with open(csv_path, mode="r", encoding=self.config.encoding, newline="") as f:
            sample: str = f.read(4096)
            f.seek(0)
            delimiter: str = self.detect_csv_delimiter(sample)
            for row in csv.DictReader(f, delimiter=delimiter):
                if row:
                    yield dict(row)

    def parse_file(self, csv_path: str) -> List[Tuple[str, str]]:
        """Parse un fichier CSV et retourne les couples (coordonnée, nom)."""
        records: List[Tuple[str, str]] = list()
        for row in self.iter_csv_rows(csv_path):
            emails, phones = self.extract_coordinates(row)
            full_name: str = self.extract_full_name(row, emails)
            if not full_name or self.config.is_contact_excluded("", label=full_name):
                continue
            for coord in emails + phones:
                if not self.config.is_contact_excluded(coord, label=full_name):
                    records.append((coord, full_name))
        return records
