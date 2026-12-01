# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module config_manager.py."""

import configparser
import json
import os
from typing import Any, Dict, List, Set, Tuple
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.geo_data import FrenchGeoCatalog


class ContactsConfig:
    """
    Gère le chargement des paramètres du pipeline contacts depuis config.ini.
    """

    DEFAULT_CONFIG_PATH: str = "config.ini"

    def __init__(self, config_path: str = DEFAULT_CONFIG_PATH) -> None:
        """Initialise et lit la configuration INI."""
        self.config_path: str = os.path.abspath(config_path)
        self.base_dir: str = os.path.dirname(self.config_path) or os.getcwd()
        self.parser: configparser.ConfigParser = configparser.ConfigParser()
        if os.path.exists(self.config_path):
            self.parser.read(self.config_path, encoding="utf-8")

        default_csv_dir: str = (
            self.parser.get("paths", "input_contacts_dir", fallback="").strip()
            or "input_contacts"
        )
        resolved_csv: str = self._resolve_path(
            "files", "csv_directory", default_csv_dir
        )
        base_norm: str = os.path.normcase(os.path.abspath(self.base_dir))
        csv_norm: str = os.path.normcase(os.path.abspath(resolved_csv))
        if (
            os.path.basename(base_norm) != "anonvault"
            and not csv_norm.startswith(base_norm + os.sep)
        ):
            resolved_csv = os.path.normpath(
                os.path.join(self.base_dir, "input_contacts")
            )
        self.csv_directory: str = resolved_csv
        raw_prefixes: str = self.parser.get(
            "files", "csv_prefixes", fallback=""
        )
        self.csv_prefixes: List[str] = [
            p.strip().lower() for p in raw_prefixes.split(",") if p.strip()
        ]
        self.encoding: str = self.parser.get(
            "files", "encoding", fallback="utf-8-sig"
        ).strip()
        self.first_names_file: str = self._resolve_path(
            "files", "first_names_file", "data/prenoms.txt"
        )
        self.suggested_first_names_file: str = self._resolve_path(
            "files",
            "suggested_first_names_file",
            "output_contacts/.intermediates/suggested_first_names.txt",
        )
        self.locations_file: str = self._resolve_path(
            "files", "locations_file", "data/villes_masquees.txt"
        )
        self.surname_collisions_file: str = self._resolve_path(
            "files", "surname_collisions_file", "data/collisions_noms.txt"
        )
        self.excluded_words_file: str = self._resolve_path(
            "files", "excluded_words_file", "data/mots_exclus.txt"
        )
        self.excluded_contacts_file: str = self._resolve_path(
            "files",
            "excluded_contacts_file",
            "output_contacts/excluded_contacts.txt",
        )
        self.overrides_file: str = self._resolve_path(
            "files",
            "overrides_file",
            "output_contacts/contacts_overrides.json",
        )
        self.output_file: str = self._resolve_path(
            "files",
            "output_file",
            "output_contacts/.intermediates/indexed_contacts.txt",
        )
        self.anonymized_output_file: str = self._resolve_path(
            "files",
            "anonymized_output_file",
            "output_contacts/.intermediates/anonymized_contacts.txt",
        )
        self.surnames_output_file: str = self._resolve_path(
            "files",
            "surnames_output_file",
            "output_contacts/.intermediates/contact_surnames.txt",
        )
        self.deduplicated_output_file: str = self._resolve_path(
            "files",
            "deduplicated_output_file",
            "output_contacts/.intermediates/deduplicated_contacts.txt",
        )
        self.inverted_output_file: str = self._resolve_path(
            "files", "inverted_output_file", "output_contacts/contacts.txt"
        )
        self.manual_contacts_file: str = self._resolve_path(
            "files", "manual_contacts_file", "output_contacts/manual_contacts.txt"
        )
        self.discovered_contacts_file: str = self._resolve_path(
            "files",
            "discovered_contacts_file",
            "output_contacts/discovered_email_contacts.txt",
        )
        self.clean_csv_output_file: str = self._resolve_path(
            "files",
            "clean_csv_output_file",
            "output_contacts/google_contacts_clean.csv",
        )
        self.clean_vcf_output_file: str = self._resolve_path(
            "files",
            "clean_vcf_output_file",
            "output_contacts/contacts_clean.vcf",
        )
        self.clean_phone_spaces: bool = self.parser.getboolean(
            "formatting", "clean_phone_spaces", fallback=False
        )
        self.lowercase_emails: bool = self.parser.getboolean(
            "formatting", "lowercase_emails", fallback=True
        )
        self.separator: str = self.parser.get(
            "formatting", "separator", fallback="="
        ).strip()
        self.merge_separator: str = self.parser.get(
            "formatting", "merge_separator", fallback="et"
        ).strip()

        self.ignored_domains: Set[str] = self._parse_csv_set(
            "anonymizer", "ignored_domains",
            "gmail, yahoo, hotmail, outlook, orange, free, sfr, laposte, icloud",
        )
        self.all_ignored_domains_norm: Set[str] = set(self.ignored_domains)
        self.entity_prefixes: Set[str] = self._parse_csv_set(
            "anonymizer", "entity_prefixes",
            "cabinet, mairie, clinique, hopital, pharmacie, laboratoire, banque, sarl, sas",
        )
        self.all_entity_prefixes_norm: Set[str] = set(self.entity_prefixes)
        self.company_keywords: Set[str] = self._parse_csv_set(
            "anonymizer", "company_keywords",
            "immobilier, communication, conseil, assurance, banque, sante, services",
        )
        self.all_company_keywords_norm: Set[str] = set(self.company_keywords)

        self.known_first_names: Set[str] = SharedCoreUtils.load_first_names_set(self.first_names_file)
        self.masked_locations: Set[str] = SharedCoreUtils.load_locations_set(self.locations_file)
        self.extra_locations: Set[str] = self._parse_csv_set("anonymizer", "extra_locations", "")
        self.masked_locations.update(self.extra_locations)
        self.all_excluded_locations_norm: Set[str] = FrenchGeoCatalog.build_normalized_set(self.masked_locations)
        self.surname_collisions: Set[str] = SharedCoreUtils.load_words_set(self.surname_collisions_file)
        self.excluded_words: Set[str] = SharedCoreUtils.load_words_set(self.excluded_words_file)
        self.domain_aliases: Dict[str, str] = self._load_domain_aliases()
        self.excluded_contact_identifiers, self.excluded_contact_labels = self._load_excluded_contacts()

    def load_overrides(self) -> Dict[str, Any]:
        """Charge les fusions (merges) et défusions (splits) depuis overrides_file."""
        default_data: Dict[str, Any] = {"merges": {}, "splits": {}}
        if not self.overrides_file or not os.path.isfile(self.overrides_file):
            return default_data
        try:
            with open(self.overrides_file, "r", encoding="utf-8") as f_in:
                raw = json.load(f_in)
            if isinstance(raw, dict):
                merges = raw.get("merges") if isinstance(raw.get("merges"), dict) else {}
                splits = raw.get("splits") if isinstance(raw.get("splits"), dict) else {}
                return {"merges": dict(merges), "splits": dict(splits)}
        except (OSError, json.JSONDecodeError):
            pass
        return default_data

    def _load_excluded_contacts(self) -> Tuple[Set[str], Set[str]]:
        """Charge les coordonnées et libellés supprimés depuis excluded_contacts_file."""
        ids: Set[str] = set()
        labels: Set[str] = set()
        if not self.excluded_contacts_file or not os.path.exists(self.excluded_contacts_file):
            return ids, labels
        with open(self.excluded_contacts_file, "r", encoding="utf-8", errors="ignore") as f:
            for raw_line in f:
                line: str = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                parts: List[str] = [p.strip() for p in line.split(self.separator, 1)] if self.separator in line else [line]
                for part in parts:
                    if not part:
                        continue
                    norm_id: str = SharedCoreUtils.normalize_identifier(part)
                    if "@" in part or SharedCoreUtils.normalize_phone_identifier(part):
                        if norm_id:
                            ids.add(norm_id)
                    else:
                        norm_lbl: str = SharedCoreUtils.normalize_compact_text(part)
                        if norm_lbl:
                            labels.add(norm_lbl)
        return ids, labels

    def is_contact_excluded(self, coordinate: str, label: str = "") -> bool:
        """Indique si une coordonnée ou un libellé figure dans la liste d'exclusion."""
        if coordinate:
            norm_coord: str = SharedCoreUtils.normalize_identifier(coordinate)
            if norm_coord and norm_coord in self.excluded_contact_identifiers:
                return True
        if label:
            norm_lbl: str = SharedCoreUtils.normalize_compact_text(label)
            if norm_lbl and norm_lbl in self.excluded_contact_labels:
                return True
        return False

    def get_csv_files(self) -> List[str]:
        """Retourne la liste des fichiers CSV et vCard (.vcf) dans csv_directory."""
        if not os.path.isdir(self.csv_directory):
            return []
        matched: List[str] = []
        for fname in sorted(os.listdir(self.csv_directory)):
            low: str = fname.lower()
            if not low.endswith((".csv", ".vcf")):
                continue
            if not self.csv_prefixes or any(low.startswith(p) for p in self.csv_prefixes):
                matched.append(os.path.join(self.csv_directory, fname))
        return matched

    def _resolve_path(self, section: str, key: str, default: str) -> str:
        """Résout un chemin relatif par rapport à config.ini."""
        raw: str = self.parser.get(section, key, fallback=default).strip()
        if os.path.isabs(raw):
            return os.path.normpath(raw)
        return os.path.normpath(os.path.join(self.base_dir, raw))

    def _parse_csv_set(self, section: str, key: str, default: str) -> Set[str]:
        """Parse une liste séparée par des virgules en ensemble normalisé."""
        raw: str = self.parser.get(section, key, fallback=default)
        res: Set[str] = set()
        for item in raw.split(","):
            norm: str = SharedCoreUtils.normalize_compact_text(item)
            if norm:
                res.add(norm)
        return res

    def _load_domain_aliases(self) -> Dict[str, str]:
        """Charge la section [domain_aliases] en minuscules."""
        aliases: Dict[str, str] = {}
        if self.parser.has_section("domain_aliases"):
            for k, v in self.parser.items("domain_aliases"):
                ck: str = k.strip().lower()
                cv: str = v.strip()
                if ck and cv:
                    aliases[ck] = cv
        return aliases
