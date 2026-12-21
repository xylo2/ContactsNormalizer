# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module deduplicator.py."""

import os
import re
from typing import Dict, List, Tuple
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils


class ContactsDeduplicator:
    """
    Lit le fichier anonymisé, dédoublonne les numéros de téléphone et adresses
    e-mail identiques, et écrit le résultat unique dans deduplicated_output_file.
    """

    def __init__(self, config: ContactsConfig) -> None:
        """Initialise le dédoublonneur avec la configuration active."""
        self.config: ContactsConfig = config

    @staticmethod
    def _normalize_contact_key(raw_contact: str) -> str:
        """Normalise une coordonnée (e-mail ou téléphone) pour dédoublonnage."""
        cleaned: str = raw_contact.strip()
        if "@" in cleaned:
            return SharedCoreUtils.normalize_email_alias(cleaned, lowercase=True)

        digits_only: str = re.sub(r"[\s.\-()]+", "", cleaned)
        fr_norm: str = SharedCoreUtils.normalize_phone_identifier(digits_only)
        if fr_norm:
            return fr_norm
        if re.match(r"^00[1-9]\d{6,14}$", digits_only):
            return "+" + digits_only[2:]
        if re.match(r"^\+[1-9]\d{6,14}$", digits_only):
            return digits_only
        return cleaned.lower()

    @staticmethod
    def _format_output_contact(raw_contact: str, norm_key: str) -> str:
        """Formate la coordonnée conservée en sortie."""
        cleaned: str = raw_contact.strip()
        if "@" in cleaned:
            return norm_key
        if re.match(r"^0[1-9]\d{8}$", norm_key) or re.match(
            r"^\+[1-9]\d{6,14}$", norm_key
        ):
            return norm_key
        return cleaned

    def _choose_preferred_label(self, existing: str, candidate: str) -> str:
        """Choisit le libellé le plus riche entre deux entrées."""
        sep: str = f" {self.config.merge_separator} "
        if sep in candidate and sep not in existing:
            return candidate
        if len(candidate) > len(existing) and " - " not in candidate:
            return candidate
        return existing

    def process(self) -> Tuple[int, int, int]:
        """Dédoublonne le fichier anonymisé et écrit le résultat."""
        if not os.path.exists(self.config.anonymized_output_file):
            raise FileNotFoundError(
                f"Le fichier anonymisé '{self.config.anonymized_output_file}' "
                "est introuvable."
            )

        entries_by_key: Dict[str, Tuple[str, str]] = {}
        ordered_keys: List[str] = []
        raw_count: int = 0

        with open(
            self.config.anonymized_output_file, mode="r", encoding="utf-8"
        ) as in_file:
            for raw_line in in_file:
                line: str = raw_line.rstrip("\r\n")
                if not line or self.config.separator not in line:
                    continue
                raw_count += 1
                raw_contact, raw_label = line.split(self.config.separator, 1)
                contact_clean: str = raw_contact.strip()
                label_clean: str = raw_label.strip()
                norm_key: str = self._normalize_contact_key(contact_clean)

                if norm_key not in entries_by_key:
                    display_contact: str = self._format_output_contact(
                        contact_clean, norm_key
                    )
                    entries_by_key[norm_key] = (display_contact, label_clean)
                    ordered_keys.append(norm_key)
                else:
                    prev_contact, prev_label = entries_by_key[norm_key]
                    best_label: str = self._choose_preferred_label(
                        prev_label, label_clean
                    )
                    entries_by_key[norm_key] = (prev_contact, best_label)

        output_lines: List[str] = [
            f"{entries_by_key[k][0]}{self.config.separator}{entries_by_key[k][1]}\n"
            for k in ordered_keys
        ]
        SharedCoreUtils.atomic_write_text(
            self.config.deduplicated_output_file,
            "".join(output_lines),
            encoding="utf-8",
        )
        written_count: int = len(output_lines)
        duplicates_removed: int = raw_count - written_count
        return raw_count, written_count, duplicates_removed
