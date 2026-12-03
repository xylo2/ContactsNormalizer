# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module anonymizer.py."""

import os
import re
from typing import Dict, List, Optional, Set, Tuple
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.contact_metadata import ContactsMetadataLoader
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.surname_exporter import ContactSurnameExporter
from contact_normalizer.text_utils import ContactTextUtils


class ContactsAnonymizer:
    """
    Lit les CSV/vCard et le fichier d'indexation pour remplacer les noms de famille
    par leurs initiales, exporter les noms de famille uniques, préserver les enseignes/sociétés
    et différencier les homonymes.
    """

    def __init__(self, config: ContactsConfig) -> None:
        """Initialise l'anonymiseur et les index internes de noms, prénoms et d'e-mails."""
        self.config: ContactsConfig = config
        self._meta: ContactsMetadataLoader = ContactsMetadataLoader(config)
        self.known_last_names_norm: Set[str] = self._meta.known_last_names_norm
        self.frequent_first_names: Set[str] = self._load_first_names()
        self.name_to_last_name: Dict[str, str] = self._meta.name_to_last_name
        self.name_to_first_email: Dict[str, str] = self._meta.name_to_first_email

    def _load_first_names(self) -> Set[str]:
        """Charge la liste des prénoms fréquents depuis le fichier partagé prenoms.txt."""
        raw_names: Set[str] = SharedCoreUtils.load_first_names_set(
            self.config.first_names_file
        )
        return {
            ContactTextUtils.normalize_text(name)
            for name in raw_names
            if name.strip()
        }

    def _clean_label_text(self, raw_label: str) -> str:
        """Retire les mentions de fournisseurs et abrège les lieux géographiques."""
        return self._meta.clean_label_text(raw_label)

    def _load_csv_metadata(self) -> None:
        """Parcourt tous les fichiers CSV et vCard pour mémoriser noms et e-mails."""
        self._meta.load_all()
    def _format_domain_display(self, domain_root: str) -> str:
        """Formate l'affichage d'un nom de domaine."""
        lower_root: str = domain_root.strip().lower()
        if lower_root in self.config.domain_aliases:
            display_val: str = self.config.domain_aliases[lower_root]
        elif "-" in lower_root:
            display_val = " ".join(w.capitalize() for w in lower_root.split("-") if w)
        else:
            display_val = domain_root
        return ContactTextUtils.abbreviate_locations_in_text(
            display_val, self.config.all_excluded_locations_norm
        )

    def _get_domain_suffix(self, email: str, contact_last_name: str, base_name: str = "") -> str:
        """Retourne ' (domaine)' sans extension si le domaine n'est pas redondant."""
        domain_root: str = ContactTextUtils.extract_domain_root(email)
        if not domain_root or domain_root in self.config.ignored_domains:
            return ""
        norm_domain: str = ContactTextUtils.normalize_text(domain_root)
        if norm_domain in self.known_last_names_norm or norm_domain in self.config.all_excluded_locations_norm:
            return ""
        if contact_last_name and norm_domain == ContactTextUtils.normalize_text(contact_last_name):
            return ""
        if base_name:
            norm_base: str = ContactTextUtils.normalize_text(base_name)
            if norm_domain == norm_base or (len(norm_domain) >= 4 and norm_domain in norm_base):
                return ""
        return f" ({self._format_domain_display(domain_root)})"

    def _anonymize_full_name(self, base_name: str, extra_chars: int = 0) -> Tuple[str, str]:
        """Formate le prénom et remplace le nom de famille par ses initiales."""
        couple_match: Optional[re.Match[str]] = re.match(r"^(.+?)\s+(et|&)\s+(.+)", base_name, flags=re.IGNORECASE)
        if couple_match:
            anon_l, last_l = self._anonymize_full_name(couple_match.group(1).strip(), extra_chars=extra_chars)
            anon_r, last_r = self._anonymize_full_name(couple_match.group(3).strip(), extra_chars=extra_chars)
            return f"{anon_l} {couple_match.group(2)} {anon_r}", f"{last_l} {last_r}".strip()

        last_name: Optional[str] = self.name_to_last_name.get(base_name)
        if last_name and base_name.endswith(last_name):
            first_part: str = ContactTextUtils.format_first_name(base_name[: -len(last_name)].strip())
            initials: str = ContactTextUtils.format_initials(last_name, extra_chars=extra_chars)
            return (f"{first_part} {initials}".strip() if first_part else initials), last_name

        if " " in base_name:
            first_raw, guessed_last = base_name.rsplit(" ", 1)
            return f"{ContactTextUtils.format_first_name(first_raw)} {ContactTextUtils.format_initials(guessed_last, extra_chars=extra_chars)}".strip(), guessed_last

        return ContactTextUtils.format_first_name(base_name), ""
    def _resolve_homonym_collision(
        self, base_name: str, initial_name: str, last_name: str, suffix: str,
        assigned_owners: Dict[str, str], identity_to_display: Dict[str, str],
    ) -> str:
        """Résout les collisions d'homonymes par extension à 2 lettres ou compteur (-2, -3)."""
        norm_id: str = ContactTextUtils.normalize_text(base_name)
        if norm_id in identity_to_display:
            return identity_to_display[norm_id]

        initial_disp: str = ContactTextUtils.sanitize_final_line(f"{initial_name}{suffix}")
        if assigned_owners.get(initial_disp) in (None, norm_id):
            assigned_owners[initial_disp] = norm_id
            identity_to_display[norm_id] = initial_disp
            return initial_disp

        base_counter: str = initial_name
        if last_name and len("".join(c for c in last_name if c.isalpha())) >= 2:
            alt_name, _ = self._anonymize_full_name(base_name, extra_chars=1)
            cand: str = ContactTextUtils.sanitize_final_line(f"{alt_name}{suffix}")
            if assigned_owners.get(cand) in (None, norm_id):
                assigned_owners[cand] = norm_id
                identity_to_display[norm_id] = cand
                return cand
            base_counter = alt_name

        stem: str = base_counter.rstrip(".")
        counter: int = 2
        while True:
            fallback: str = ContactTextUtils.sanitize_final_line(f"{stem}-{counter}{suffix}")
            if assigned_owners.get(fallback) in (None, norm_id):
                assigned_owners[fallback] = norm_id
                identity_to_display[norm_id] = fallback
                return fallback
            counter += 1

    def export_surnames_file(
        self, resolved_surname_aliases: Optional[Dict[str, str]] = None
    ) -> int:
        """Exporte les noms de famille uniques de personnes physiques dans contact_surnames.txt."""
        exporter = ContactSurnameExporter(self.config, self.frequent_first_names)
        return exporter.export(
            self.name_to_last_name,
            resolved_surname_aliases=resolved_surname_aliases,
        )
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
            return f"{contact_val}{self.config.separator}{ContactTextUtils.sanitize_final_line(base_name)}\n"

        is_entity: bool = ContactTextUtils.is_non_person_entity(
            base_name, contact_val, self.config.entity_prefixes,
            self.config.company_keywords, self.frequent_first_names,
        )
        email_ref: str = (
            contact_val if "@" in contact_val else self.name_to_first_email.get(base_name, "")
        )
        if is_entity:
            ent_label: str = ContactTextUtils.format_entity_label(base_name)
            suffix: str = existing_paren or (
                self._get_domain_suffix(email_ref, "", base_name) if email_ref else ""
            )
            return f"{contact_val}{self.config.separator}{ContactTextUtils.sanitize_final_line(f'{ent_label}{suffix}')}\n"

        anon_name, last_name = self._anonymize_full_name(base_name)
        suffix = existing_paren or (
            self._get_domain_suffix(email_ref, last_name, base_name) if email_ref else ""
        )
        final_right: str = self._resolve_homonym_collision(
            base_name, anon_name, last_name, suffix, assigned_owners, identity_to_display
        )
        if last_name:
            norm_last: str = SharedCoreUtils.normalize_token(last_name)
            surname_alias: str = ContactSurnameExporter.extract_surname_alias(
                base_name, last_name, final_right
            )
            if norm_last and surname_alias and norm_last not in resolved_surname_aliases:
                resolved_surname_aliases[norm_last] = surname_alias
        return f"{contact_val}{self.config.separator}{final_right}\n"

    def process(self) -> int:
        """Exécute l'anonymisation complète, exporte les noms de famille et écrit le fichier."""
        self._load_csv_metadata()
        if not os.path.exists(self.config.output_file):
            raise FileNotFoundError(
                f"Le fichier d'indexation '{self.config.output_file}' est introuvable."
            )
        assigned_owners: Dict[str, str] = {}
        identity_to_display: Dict[str, str] = {}
        resolved_surname_aliases: Dict[str, str] = {}
        output_lines: List[str] = []

        with open(self.config.output_file, mode="r", encoding="utf-8") as in_file:
            for raw_line in in_file:
                line: str = raw_line.rstrip("\r\n")
                if not line or self.config.separator not in line:
                    continue
                contact_val, raw_full_name = line.split(self.config.separator, 1)
                output_lines.append(
                    self._anonymize_single_entry(
                        contact_val.strip(), raw_full_name,
                        assigned_owners, identity_to_display, resolved_surname_aliases,
                    )
                )

        SharedCoreUtils.atomic_write_text(
            self.config.anonymized_output_file, "".join(output_lines), encoding="utf-8"
        )
        self.export_surnames_file(resolved_surname_aliases=resolved_surname_aliases)
        return len(output_lines)
