# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module csv_reader.py."""

import csv
import os
import re
from typing import Dict, List, Optional, Set, Tuple
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.identity_resolver import ContactIdentityResolver
from contact_normalizer.text_utils import ContactTextUtils


class GoogleContactsReader:
    """
    Lit les exports CSV Google Contacts et Microsoft 365 / Outlook (FR/EN),
    fusionne les prénoms composés, corrige les inversions, détecte les
    enseignes ou contacts couples et déduit l'identité depuis l'e-mail.
    """

    COMMON_NICKNAMES: Dict[str, str] = ContactIdentityResolver.COMMON_NICKNAMES

    def __init__(self, config: ContactsConfig) -> None:
        """Initialise le lecteur et charge la liste des prénoms fréquents."""
        self.config: ContactsConfig = config
        self.frequent_first_names: Set[str] = set()
        self.norm_to_display_first_name: Dict[str, str] = {}
        self._resolver: ContactIdentityResolver = ContactIdentityResolver(
            self.frequent_first_names, self.norm_to_display_first_name
        )
        self._load_first_names()

    def _normalize_name_token(self, text: str) -> str:
        """Normalise un prénom ou nom (minuscules, sans accents ni espaces)."""
        return self._resolver.normalize_name_token(text)

    def _sanitize_name_part(self, raw_part: str) -> str:
        """Nettoie un prénom ou un nom : retire guillemets, e-mails et crochets."""
        cleaned: str = raw_part.strip().strip('"').strip()
        if not cleaned or "@" in cleaned or ("\x3c" in cleaned and "\x3e" in cleaned):
            return ""
        cleaned = re.sub(r"\[[^\]]*\]", "", cleaned).strip().strip('"').strip()
        if not cleaned or not any(ch.isalnum() for ch in cleaned):
            return ""
        cleaned = re.sub(r"([^\w\s\)\.]+)$", "", cleaned).strip()
        cleaned = re.sub(r"\.{2,}$", ".", cleaned)
        return re.sub(r"\){2,}$", ")", cleaned)
    def _load_first_names(self) -> None:
        """Charge et normalise la liste des prénoms fréquents."""
        if not os.path.exists(self.config.first_names_file):
            print(
                f"[AVERTISSEMENT] Fichier de prénoms introuvable : "
                f"'{self.config.first_names_file}'"
            )
            return

        with open(self.config.first_names_file, mode="r", encoding="utf-8") as f:
            for line in f:
                raw: str = line.strip()
                if not raw or raw.startswith("#"):
                    continue
                cleaned: str = self._normalize_name_token(raw)
                if cleaned:
                    self.frequent_first_names.add(cleaned)
                    if (
                        cleaned not in self.norm_to_display_first_name
                        or raw.lower() != cleaned
                    ):
                        self.norm_to_display_first_name[cleaned] = (
                            self._capitalize_word_segment(raw)
                        )

    def _capitalize_word_segment(self, raw_text: str) -> str:
        """Met en majuscule la première lettre de chaque segment."""
        return self._resolver.capitalize_word_segment(raw_text)

    def _strip_glued_trailing_initial(self, token: str) -> str:
        """Sépare une initiale majuscule collée en fin de prénom ('SophieD' -> 'Sophie')."""
        match: Optional[re.Match[str]] = re.match(
            r"^([A-ZÉÈÊËÀÂÄÎÏÔÖÙÛÜÇ][a-zéèêëàâäîïôöùûüç]{2,})([A-ZÉÈÊËÀÂÄÎÏÔÖÙÛÜÇ])$",
            token.strip(),
        )
        if match:
            stem: str = match.group(1)
            if self._normalize_name_token(stem) in self.frequent_first_names:
                return stem
        return token

    def _resolve_first_name_display(self, token: str) -> Optional[str]:
        """Vérifie si un jeton est un prénom connu ou un diminutif courant."""
        return self._resolver.resolve_first_name_display(token)

    def _format_org_label(self, raw_org: str) -> str:
        """Capitalise la première lettre de l'enseigne ainsi que ses prénoms."""
        return self._resolver.format_org_label(raw_org)

    def _extract_identity_from_email(
        self, emails: List[str]
    ) -> Optional[Tuple[str, str]]:
        """Cherche une adresse nominative contenant un prénom fréquent."""
        return self._resolver.extract_identity_from_email(emails)

    def _infer_last_name_from_emails(
        self, first_name: str, emails: List[str]
    ) -> str:
        """Déduit un nom de famille depuis les adresses e-mail associées."""
        return self._resolver.infer_last_name_from_emails(first_name, emails)

    def _format_couple_from_paired_fields(
        self, clean_first: str, clean_last: str
    ) -> Optional[str]:
        """Détecte et formate un couple saisi dans les champs Prénom et Nom."""
        return self._resolver.format_couple_from_paired_fields(clean_first, clean_last)
    @staticmethod
    def _get_first_non_empty_field(
        row: Dict[str, str], candidates: Tuple[str, ...]
    ) -> str:
        """Retourne la première valeur non vide parmi les colonnes candidates."""
        lower_map: Dict[str, str] = {
            k.strip().lower(): (v or "").strip() for k, v in row.items() if k
        }
        for cand in candidates:
            val: str = lower_map.get(cand.lower(), "")
            if val:
                return val
        return ""

    def _resolve_raw_name_parts(
        self, row: Dict[str, str], row_emails: List[str]
    ) -> Tuple[str, str, str, Optional[str]]:
        """Extrait les composants bruts (prénom, deuxième prénom, nom) ou une identité directe."""
        raw_first = self._get_first_non_empty_field(row, ("First Name", "Given Name", "Prénom", "Prenom"))
        raw_middle = self._get_first_non_empty_field(row, ("Middle Name", "Additional Name", "Deuxième prénom", "Deuxieme prenom"))
        raw_last = self._get_first_non_empty_field(row, ("Last Name", "Family Name", "Nom de famille", "Nom"))

        clean_first = self._strip_glued_trailing_initial(self._sanitize_name_part(raw_first))
        clean_middle = self._sanitize_name_part(raw_middle)
        clean_last = self._sanitize_name_part(raw_last)

        if clean_first or clean_middle or clean_last:
            return clean_first, clean_middle, clean_last, None

        raw_full = self._get_first_non_empty_field(row, ("Name", "Nom complet", "Display Name", "Nom affiché"))
        if not raw_full:
            email_only = self._extract_identity_from_email(row_emails)
            if email_only:
                print(f"[IDENTITÉ DÉDUITE MAIL] {row_emails} -> '{email_only[0]} {email_only[1]}'")
                return "", "", "", f"{email_only[0]} {email_only[1]}"
            return "", "", "", ""
        if "\x3c" in raw_full or "@" in raw_full:
            return "", "", "", raw_full
        if " " in raw_full:
            p_first, p_last = raw_full.split(" ", 1)
            clean_first = self._strip_glued_trailing_initial(self._sanitize_name_part(p_first))
            clean_last = self._sanitize_name_part(p_last)
        else:
            clean_first = self._strip_glued_trailing_initial(self._sanitize_name_part(raw_full))
        return clean_first, "", clean_last, None
    def _extract_full_name(self, row: Dict[str, str], row_emails: List[str]) -> str:
        """Construit la chaîne 'Prénom Nom' depuis les colonnes CSV/vCard."""
        clean_first, clean_middle, clean_last, direct = self._resolve_raw_name_parts(row, row_emails)
        if direct is not None:
            return direct
        if clean_middle and re.search(r"\b(?:et|&)\b", clean_middle, flags=re.IGNORECASE):
            return " ".join(p for p in (clean_first, clean_middle, clean_last) if p)
        if not clean_middle:
            paired_couple = self._format_couple_from_paired_fields(clean_first, clean_last)
            if paired_couple:
                return paired_couple
        if clean_first and not clean_middle and not clean_last and row_emails:
            inferred = self._infer_last_name_from_emails(clean_first, row_emails)
            if inferred:
                print(f"[NOM DÉDUIT] '{clean_first}' + {row_emails} -> '{clean_first} {inferred}'")
                return f"{clean_first} {inferred}"
        org_candidate = " ".join(p for p in (clean_first, clean_middle, clean_last) if p)
        org_with_mail = self._resolver.try_resolve_org_with_email(org_candidate, row_emails)
        if org_with_mail:
            return org_with_mail
        return self._resolver.assemble_person_name(clean_first, clean_middle, clean_last, row_emails)

    def _is_contact_column(self, col_name: str) -> Tuple[bool, bool]:
        """Détermine si une colonne CSV contient un téléphone ou une adresse e-mail."""
        lower_col: str = col_name.strip().lower()
        ignored = ("type", "label", "étiquette", "etiquette", "display name", "nom affiché", "nom affiche")
        if any(marker in lower_col for marker in ignored):
            return False, False
        is_phone = any(k in lower_col for k in ("phone", "téléphone", "telephone", "tél.", "tel."))
        is_email = any(k in lower_col for k in ("e-mail", "email", "mail", "adresse de messagerie", "courriel"))
        return is_phone, is_email

    def _normalize_value(self, raw_val: str, is_phone: bool, is_email: bool) -> str:
        """Applique les règles de nettoyage définies dans config.ini sur une coordonnée."""
        cleaned: str = raw_val.strip()
        if is_phone and self.config.clean_phone_spaces:
            cleaned = re.sub(r"[\s\-\.]", "", cleaned)
        if is_email:
            cleaned = ContactTextUtils.normalize_email_alias(cleaned)
            if self.config.lowercase_emails:
                cleaned = cleaned.lower()
        return cleaned

    @staticmethod
    def _detect_csv_delimiter(sample: str) -> str:
        """Détecte automatiquement si le CSV utilise ',' ou ';'."""
        first_line: str = next(iter(sample.splitlines()), "")
        return ";" if first_line.count(";") > first_line.count(",") else ","

    def _parse_csv_row(
        self, row: Dict[str, str], target_cols: List[Tuple[str, bool, bool]]
    ) -> List[Tuple[str, str]]:
        """Extrait les paires (coordonnée, nom complet) d'une ligne CSV."""
        row_values: List[str] = []
        row_emails: List[str] = []
        for col_name, is_phone, is_email in target_cols:
            cell_value: str = (row.get(col_name) or "").strip()
            if not cell_value:
                continue
            for sub_val in cell_value.split(":::"):
                normalized = self._normalize_value(sub_val, is_phone, is_email)
                if normalized:
                    row_values.append(normalized)
                    if is_email:
                        row_emails.append(normalized)
        full_name: str = self._extract_full_name(row, row_emails)
        return [(val, full_name) for val in row_values] if full_name else []

    def parse_file(self, file_path: str) -> List[Tuple[str, str]]:
        """Parcourt un fichier CSV et retourne la liste des paires (coordonnée, nom)."""
        if not os.path.exists(file_path):
            print(f"[AVERTISSEMENT] Fichier introuvable ignoré : '{file_path}'")
            return []
        results: List[Tuple[str, str]] = []
        with open(file_path, mode="r", encoding=self.config.encoding, newline="") as csv_file:
            sample: str = csv_file.read(4096)
            csv_file.seek(0)
            delimiter: str = self._detect_csv_delimiter(sample)
            reader = csv.DictReader(csv_file, delimiter=delimiter)
            if not reader.fieldnames:
                return []
            target_cols = [
                (col, *self._is_contact_column(col))
                for col in reader.fieldnames
                if any(self._is_contact_column(col))
            ]
            for row in reader:
                results.extend(self._parse_csv_row(row, target_cols))
        print(f"[INFO] {len(results)} entrée(s) extraite(s) depuis '{file_path}' (délimiteur '{delimiter}').")
        return results
