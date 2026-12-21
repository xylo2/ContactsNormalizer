# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module surname_exporter.py."""

import re
from typing import Dict, List, Optional, Set, Tuple
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.text_utils import ContactTextUtils


class ContactSurnameExporter:
    """
    Extrait et exporte les noms de famille uniques des contacts vers
    surnames_output_file (format 'NomDeFamille=Alias').
    """

    def __init__(self, config: ContactsConfig, frequent_first_names: Set[str]) -> None:
        """Initialise l'exporteur avec la configuration active."""
        self.config: ContactsConfig = config
        self.frequent_first_names: Set[str] = frequent_first_names

    @staticmethod
    def extract_surname_alias(base_name: str, last_name: str, final_right: str) -> str:
        """Extrait l'alias attribué au nom de famille depuis le résultat."""
        clean_right: str = re.sub(r"\s*\([^)]*\)\s*$", "", final_right).strip()
        if not clean_right or not last_name:
            return ""
        first_raw: str = ""
        if base_name.endswith(last_name):
            first_raw = base_name[: -len(last_name)].strip()
        fmt_first: str = (
            ContactTextUtils.format_first_name(first_raw) if first_raw else ""
        )
        if fmt_first and clean_right.startswith(fmt_first):
            candidate: str = clean_right[len(fmt_first) :].strip()
            if candidate:
                return candidate
        parts: List[str] = clean_right.split()
        if len(parts) >= 2:
            return parts[-1].strip()
        return ""

    def _has_known_first_name(self, base_name: str, last_name: str) -> bool:
        """Vérifie que le contact associé possède au moins un prénom connu."""
        if not base_name.endswith(last_name):
            return False
        first_raw: str = base_name[: -len(last_name)].strip()
        tokens: List[str] = [
            SharedCoreUtils.normalize_token(t)
            for t in re.split(r"[\s\-]+", first_raw)
            if t.strip()
        ]
        return any(tok in self.frequent_first_names for tok in tokens if tok)

    def export(
        self,
        name_to_last_name: Dict[str, str],
        resolved_surname_aliases: Optional[Dict[str, str]] = None,
    ) -> int:
        """Exporte les noms de famille uniques vers surnames_output_file."""
        resolved_map: Dict[str, str] = resolved_surname_aliases or {}
        surnames_by_norm: Dict[str, Tuple[str, str]] = {}
        for base_name, last_name in name_to_last_name.items():
            cleaned: str = last_name.strip()
            if not cleaned or not self._has_known_first_name(base_name, last_name):
                continue
            norm_token: str = SharedCoreUtils.normalize_token(cleaned)
            if (
                not norm_token
                or norm_token in self.frequent_first_names
                or norm_token in self.config.surname_collisions
            ):
                continue
            if norm_token not in surnames_by_norm:
                display_surname: str = ContactTextUtils.format_first_name(cleaned)
                alias_val: str = resolved_map.get(
                    norm_token
                ) or ContactTextUtils.format_initials(display_surname)
                if alias_val:
                    surnames_by_norm[norm_token] = (display_surname, alias_val)

        sorted_entries: List[Tuple[str, str]] = [
            surnames_by_norm[k] for k in sorted(surnames_by_norm.keys())
        ]
        output_lines: List[str] = [
            f"{surname} {self.config.separator} {alias}\n"
            for surname, alias in sorted_entries
        ]
        SharedCoreUtils.atomic_write_text(
            self.config.surnames_output_file,
            "".join(output_lines),
            encoding="utf-8",
        )
        return len(sorted_entries)
