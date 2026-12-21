# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module output_writer.py."""

import re
from typing import Dict, List, Tuple
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils


class ContactsOutputWriter:
    """
    Fusionne les doublons de coordonnées en conservant l'ordre d'apparition et
    écrit le fichier final d'indexation de façon atomique.
    """

    def __init__(self, config: ContactsConfig) -> None:
        """Initialise le rédacteur avec la configuration active."""
        self.config: ContactsConfig = config

    def write(self, records: List[Tuple[str, str]]) -> int:
        """Agrège les noms par coordonnée normalisée et écrit output_file."""
        ordered_keys: List[str] = []
        display_contact_by_key: Dict[str, str] = {}
        names_by_key: Dict[str, List[str]] = {}

        for contact, full_name in records:
            norm_key: str = SharedCoreUtils.normalize_identifier(contact)
            if not norm_key:
                continue

            if norm_key not in names_by_key:
                ordered_keys.append(norm_key)
                display_contact: str = (
                    re.sub(r"\s+", "", contact.strip())
                    if self.config.clean_phone_spaces and "@" not in contact
                    else contact.strip()
                )
                display_contact_by_key[norm_key] = display_contact
                names_by_key[norm_key] = [full_name]
            elif full_name not in names_by_key[norm_key]:
                names_by_key[norm_key].append(full_name)

        joiner: str = f" {self.config.merge_separator} "
        output_lines: List[str] = [
            f"{display_contact_by_key[key]}{self.config.separator}"
            f"{joiner.join(names_by_key[key])}\n"
            for key in ordered_keys
        ]
        SharedCoreUtils.atomic_write_text(
            self.config.output_file, "".join(output_lines), encoding="utf-8"
        )
        return len(output_lines)
