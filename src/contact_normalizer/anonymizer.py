# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module anonymizer.py."""

import os
from typing import Dict, List, Optional, Set, Tuple
from contact_normalizer.alias_formatter import ContactAliasFormatter
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.contact_metadata import ContactsMetadataLoader
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.surname_exporter import ContactSurnameExporter
from contact_normalizer.text_utils import ContactTextUtils


class ContactsAnonymizer:
    """
    Anonymise les noms de famille en initiales, exporte les noms uniques,
    préserve les enseignes/sociétés et différencie les homonymes.
    """

    def __init__(self, config: ContactsConfig) -> None:
        """Initialise l'anonymiseur et les index internes."""
        self.config: ContactsConfig = config
        self._meta: ContactsMetadataLoader = ContactsMetadataLoader(config)
        self.known_last_names_norm: Set[str] = self._meta.known_last_names_norm
        self.frequent_first_names: Set[str] = set(config.known_first_names)
        self.name_to_last_name: Dict[str, str] = self._meta.name_to_last_name
        self.name_to_first_email: Dict[str, str] = self._meta.name_to_first_email
        self._formatter: ContactAliasFormatter = ContactAliasFormatter(
            config, self.known_last_names_norm, self.name_to_last_name
        )

    def _clean_label_text(self, raw_label: str) -> str:
        """Retire les mentions de fournisseurs et abrège les lieux géographiques."""
        return self._meta.clean_label_text(raw_label)

    def _load_csv_metadata(self) -> None:
        """Parcourt les fichiers CSV et vCard pour mémoriser noms et e-mails."""
        self._meta.load_all()

    def _get_domain_suffix(
        self, email: str, contact_last_name: str, base_name: str = ""
    ) -> str:
        """Retourne ' (domaine)' sans extension si le domaine n'est pas redondant."""
        return self._formatter.get_domain_suffix(email, contact_last_name, base_name)

    def _anonymize_full_name(
        self, base_name: str, extra_chars: int = 0
    ) -> Tuple[str, str]:
        """Formate le prénom et remplace le nom de famille par ses initiales."""
        return self._formatter.anonymize_full_name(base_name, extra_chars=extra_chars)

    def export_surnames_file(
        self, resolved_surname_aliases: Optional[Dict[str, str]] = None
    ) -> int:
        """Exporte les noms de famille uniques vers contact_surnames.txt."""
        exporter = ContactSurnameExporter(self.config, self.frequent_first_names)
        return exporter.export(
            self.name_to_last_name,
            resolved_surname_aliases=resolved_surname_aliases,
        )

    def _record_surname_alias(
        self,
        base_name: str,
        last_name: str,
        final_right: str,
        resolved_surname_aliases: Dict[str, str],
    ) -> None:
        """Mémorise l'initiale retenue pour un nom de famille."""
        if not last_name:
            return
        norm_last: str = SharedCoreUtils.normalize_token(last_name)
        surname_alias: str = ContactSurnameExporter.extract_surname_alias(
            base_name, last_name, final_right
        )
        if norm_last and surname_alias and norm_last not in resolved_surname_aliases:
            resolved_surname_aliases[norm_last] = surname_alias

    def _format_entity_entry(
        self, base_name: str, existing_paren: str, email_ref: str
    ) -> str:
        """Formate le libellé anonymisé d'une personne morale ou enseigne."""
        ent_label: str = ContactTextUtils.format_entity_label(base_name)
        suffix: str = existing_paren or (
            self._get_domain_suffix(email_ref, "", base_name) if email_ref else ""
        )
        return ContactTextUtils.sanitize_final_line(f"{ent_label}{suffix}")

    def _anonymize_single_entry(
        self,
        contact_val: str,
        raw_full_name: str,
        assigned_owners: Dict[str, str],
        identity_to_display: Dict[str, str],
        resolved_surname_aliases: Dict[str, str],
    ) -> str:
        """Anonymise une paire (coordonnée, libellé) et met à jour les index."""
        base_name, existing_paren, is_rfc = ContactTextUtils.clean_display_name(
            self._clean_label_text(raw_full_name)
        )
        if is_rfc:
            clean_rfc: str = ContactTextUtils.sanitize_final_line(base_name)
            return f"{contact_val}{self.config.separator}{clean_rfc}\n"

        email_ref: str = (
            contact_val
            if "@" in contact_val
            else self.name_to_first_email.get(base_name, "")
        )
        if ContactTextUtils.is_non_person_entity(
            base_name,
            contact_val,
            self.config.entity_prefixes,
            self.config.company_keywords,
            self.frequent_first_names,
        ):
            clean_ent: str = self._format_entity_entry(
                base_name, existing_paren, email_ref
            )
            return f"{contact_val}{self.config.separator}{clean_ent}\n"

        anon_name, last_name = self._anonymize_full_name(base_name)
        suffix = existing_paren or (
            self._get_domain_suffix(email_ref, last_name, base_name)
            if email_ref
            else ""
        )
        final_right: str = self._formatter.resolve_homonym_collision(
            base_name,
            anon_name,
            last_name,
            suffix,
            assigned_owners,
            identity_to_display,
        )
        self._record_surname_alias(
            base_name, last_name, final_right, resolved_surname_aliases
        )
        return f"{contact_val}{self.config.separator}{final_right}\n"

    def process(self) -> int:
        """Exécute l'anonymisation, exporte les noms et écrit le fichier."""
        self._load_csv_metadata()
        if not os.path.exists(self.config.output_file):
            raise FileNotFoundError(
                f"Le fichier d'indexation '{self.config.output_file}' est introuvable."
            )
        assigned_owners: Dict[str, str] = {}
        identity_to_display: Dict[str, str] = {}
        resolved_surname_aliases: Dict[str, str] = {}
        output_lines: List[str] = list()

        with open(self.config.output_file, mode="r", encoding="utf-8") as in_file:
            for raw_line in in_file:
                line: str = raw_line.rstrip("\r\n")
                if not line or self.config.separator not in line:
                    continue
                contact_val, raw_full_name = line.split(self.config.separator, 1)
                output_lines.append(
                    self._anonymize_single_entry(
                        contact_val.strip(),
                        raw_full_name,
                        assigned_owners,
                        identity_to_display,
                        resolved_surname_aliases,
                    )
                )

        SharedCoreUtils.atomic_write_text(
            self.config.anonymized_output_file, "".join(output_lines), encoding="utf-8"
        )
        self.export_surnames_file(resolved_surname_aliases=resolved_surname_aliases)
        return len(output_lines)
