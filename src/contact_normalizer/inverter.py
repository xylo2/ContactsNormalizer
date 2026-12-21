# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module inverter.py."""

import os
from typing import List, Tuple
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils


class ContactsInverter:
    """
    Utilitaire autonome d'inversion de fichier ('Coordonnée=Alias' vers
    'Alias=Coordonnée') trié par ordre alphabétique.
    """

    def __init__(self, config: ContactsConfig) -> None:
        """Initialise l'inverseur avec la configuration active."""
        self.config: ContactsConfig = config

    def process(self) -> int:
        """Inverse et trie les paires puis écrit le fichier final."""
        if not os.path.exists(self.config.deduplicated_output_file):
            raise FileNotFoundError(
                f"Le fichier dédoublonné "
                f"'{self.config.deduplicated_output_file}' est introuvable."
            )

        inverted_entries: List[Tuple[str, str]] = list()
        with open(
            self.config.deduplicated_output_file, mode="r", encoding="utf-8"
        ) as in_file:
            for raw_line in in_file:
                line: str = raw_line.rstrip("\r\n")
                if not line or self.config.separator not in line:
                    continue
                contact_val, alias_val = line.split(self.config.separator, 1)
                contact_clean: str = contact_val.strip()
                alias_clean: str = alias_val.strip()
                if contact_clean and alias_clean:
                    inverted_entries.append((alias_clean, contact_clean))

        inverted_entries.sort(key=lambda pair: (pair[0].lower(), pair[1].lower()))
        output_lines: List[str] = [
            f"{alias_val}{self.config.separator}{contact_val}\n"
            for alias_val, contact_val in inverted_entries
        ]
        SharedCoreUtils.atomic_write_text(
            self.config.inverted_output_file,
            "".join(output_lines),
            encoding="utf-8",
        )
        return len(output_lines)
