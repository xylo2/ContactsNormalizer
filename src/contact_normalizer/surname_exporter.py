# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module surname_exporter.py."""

import re
from typing import Dict, List, Optional, Set
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.text_utils import ContactTextUtils


class ContactSurnameExporter:
    """
    Extrait et exporte les noms de famille uniques des personnes physiques
    vers contact_surnames.txt en filtrant prénoms, sociétés, lieux et mots communs.
    """

    TITLE_MARKERS: Set[str] = {
        "dr", "docteur", "pr", "professeur", "mme",
        "madame", "m", "monsieur", "me", "maitre",
    }
    GENERIC_STOPWORDS: Set[str] = {
        "le", "la", "les", "de", "du", "des", "un", "une", "et", "en",
        "sarl", "sas", "sa", "eurl", "sci", "association", "cabinet",
    }

    def __init__(
        self, config: ContactsConfig, frequent_first_names: Set[str]
    ) -> None:
        """Initialise l'exportateur de noms de famille."""
        self.config: ContactsConfig = config
        self.frequent_first_names: Set[str] = frequent_first_names

    def has_known_first_name_in_label(self, base_name: str, raw_last: str) -> bool:
        """Vérifie qu'au moins un mot hors nom de famille est un prénom ou titre connu."""
        last_norm: str = ContactTextUtils.normalize_text(raw_last)
        for tok in re.split(r"[\s\-'\u2019]+", base_name.strip()):
            norm_tok: str = ContactTextUtils.normalize_text(tok)
            if not norm_tok or norm_tok == last_norm:
                continue
            if norm_tok in self.frequent_first_names or norm_tok in self.TITLE_MARKERS:
                return True
        return False

    @staticmethod
    def extract_surname_alias(
        base_name: str, last_name: str, final_display: str
    ) -> str:
        """Extrait le suffixe d'initiale attribué au nom de famille dans le libellé final."""
        clean_disp: str = re.sub(r"\s*\([^)]+\)\s*$", "", final_display).strip()
        if last_name and base_name.endswith(last_name):
            first_raw: str = base_name[: -len(last_name)].strip()
            formatted_first: str = ContactTextUtils.format_first_name(first_raw)
            if formatted_first and clean_disp.startswith(formatted_first + " "):
                extracted: str = clean_disp[len(formatted_first) :].strip()
                if extracted:
                    return extracted
        tokens: List[str] = clean_disp.split()
        return tokens[-1] if len(tokens) >= 2 else f"{last_name.strip()[:1].upper()}."
    def _is_valid_surname_token(self, raw_part: str, clean_part: str) -> bool:
        """Vérifie qu'un segment de nom de famille est éligible à l'export."""
        if len(clean_part) < 4 or any(ch.isdigit() for ch in raw_part):
            return False
        norm_part: str = SharedCoreUtils.normalize_token(clean_part)
        compact_part: str = ContactTextUtils.normalize_text(clean_part)
        if (
            len(norm_part) < 4
            or norm_part in self.frequent_first_names
            or compact_part in self.frequent_first_names
            or norm_part in self.config.surname_collisions
            or norm_part in self.config.excluded_words
            or norm_part in self.GENERIC_STOPWORDS
        ):
            return False
        return (
            compact_part not in self.config.all_excluded_locations_norm
            and compact_part not in self.config.all_company_keywords_norm
            and compact_part not in self.config.all_ignored_domains_norm
        )

    def export(
        self,
        name_to_last_name: Dict[str, str],
        resolved_surname_aliases: Optional[Dict[str, str]] = None,
    ) -> int:
        """Écrit les noms de famille uniques dans contact_surnames.txt."""
        resolved_map: Dict[str, str] = resolved_surname_aliases or {}
        surnames_map: Dict[str, str] = {}
        for base_name, raw_last in name_to_last_name.items():
            if ContactTextUtils.is_non_person_entity(
                base_name, "", self.config.entity_prefixes,
                self.config.company_keywords, self.frequent_first_names,
            ):
                continue
            if not self.has_known_first_name_in_label(base_name, raw_last):
                continue
            for part in re.split(r"[\s\-]+", raw_last.strip()):
                clean_part: str = re.sub(
                    r"[^A-Za-zÉÈÊËÀÂÄÎÏÔÖÙÛÜÇéèêëàâäîïôöùûüç']", "", part
                )
                if not self._is_valid_surname_token(part, clean_part):
                    continue
                norm_part: str = SharedCoreUtils.normalize_token(clean_part)
                if norm_part not in surnames_map:
                    display_last: str = clean_part.capitalize()
                    alias_val: str = resolved_map.get(
                        norm_part, f"{display_last[:1].upper()}."
                    )
                    surnames_map[norm_part] = f"{display_last} = {alias_val}"

        sorted_lines: List[str] = [
            "# NOMS DE FAMILLE EXTRAITS DES CONTACTS (GÉNÉRÉ AUTOMATIQUEMENT)\n\n"
        ] + [f"{surnames_map[k]}\n" for k in sorted(surnames_map.keys())]
        SharedCoreUtils.atomic_write_text(
            self.config.surnames_output_file, "".join(sorted_lines), encoding="utf-8"
        )
        return len(surnames_map)
