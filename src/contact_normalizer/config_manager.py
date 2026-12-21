# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Gestionnaire de configuration INI pour ContactsNormalizer."""

import configparser
import os
from typing import Any, Dict, List, Set, Tuple
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.excluded_contacts_store import ExcludedContactsStore
from contact_normalizer.geo_data import FrenchGeoCatalog
from contact_normalizer.overrides_store import ContactOverridesStore


class ContactsConfig:
    """Gère le chargement des paramètres du pipeline contacts depuis config.ini."""

    DEFAULT_CONFIG_PATH: str = "config.ini"
    _PATH_DEFAULTS: Tuple[Tuple[str, str, str], ...] = (
        ("first_names_file", "first_names_file", "data/prenoms.txt"),
        ("locations_file", "locations_file", "data/villes_masquees.txt"),
        (
            "surname_collisions_file",
            "surname_collisions_file",
            "data/collisions_noms.txt",
        ),
        ("excluded_words_file", "excluded_words_file", "data/mots_exclus.txt"),
        (
            "suggested_first_names_file",
            "suggested_first_names_file",
            "output_contacts/.intermediates/suggested_first_names.txt",
        ),
        (
            "excluded_contacts_file",
            "excluded_contacts_file",
            "output_contacts/excluded_contacts.txt",
        ),
        (
            "overrides_file",
            "overrides_file",
            "output_contacts/contacts_overrides.json",
        ),
        (
            "output_file",
            "output_file",
            "output_contacts/.intermediates/indexed_contacts.txt",
        ),
        (
            "anonymized_output_file",
            "anonymized_output_file",
            "output_contacts/.intermediates/anonymized_contacts.txt",
        ),
        (
            "surnames_output_file",
            "surnames_output_file",
            "output_contacts/.intermediates/contact_surnames.txt",
        ),
        (
            "deduplicated_output_file",
            "deduplicated_output_file",
            "output_contacts/.intermediates/deduplicated_contacts.txt",
        ),
        (
            "inverted_output_file",
            "inverted_output_file",
            "output_contacts/contacts.txt",
        ),
        (
            "manual_contacts_file",
            "manual_contacts_file",
            "output_contacts/manual_contacts.txt",
        ),
        (
            "discovered_contacts_file",
            "discovered_contacts_file",
            "output_contacts/discovered_email_contacts.txt",
        ),
        (
            "clean_csv_output_file",
            "clean_csv_output_file",
            "output_contacts/google_contacts_clean.csv",
        ),
        (
            "clean_vcf_output_file",
            "clean_vcf_output_file",
            "output_contacts/contacts_clean.vcf",
        ),
    )

    def __init__(self, config_path: str = DEFAULT_CONFIG_PATH) -> None:
        """Initialise et lit la configuration INI."""
        self.config_path: str = os.path.abspath(config_path)
        self.base_dir: str = os.path.dirname(self.config_path) or os.getcwd()
        self.parser: configparser.ConfigParser = configparser.ConfigParser()
        if os.path.exists(self.config_path):
            self.parser.read(self.config_path, encoding="utf-8")
        self._init_paths()
        self._init_formatting_and_rules()
        self._init_lexicons()

    def _resolve_isolated_csv_dir(self) -> str:
        """Résout csv_directory et l'isole dans base_dir pour un workspace."""
        default_csv: str = (
            self.parser.get("paths", "input_contacts_dir", fallback="").strip()
            or "input_contacts"
        )
        resolved: str = self._resolve_path("files", "csv_directory", default_csv)
        if not self.parser.has_section("paths"):
            return resolved
        ws_norm: str = os.path.normcase(self.base_dir)
        csv_norm: str = os.path.normcase(resolved)
        if csv_norm != ws_norm and not csv_norm.startswith(ws_norm + os.sep):
            isolated: str = os.path.normpath(
                os.path.join(self.base_dir, "input_contacts")
            )
            if os.path.isfile(self.config_path):
                if not self.parser.has_section("files"):
                    self.parser.add_section("files")
                self.parser.set("files", "csv_directory", isolated)
                try:
                    with open(self.config_path, "w", encoding="utf-8") as f_out:
                        self.parser.write(f_out)
                except OSError:
                    pass
            return isolated
        return resolved

    def _init_paths(self) -> None:
        """Initialise le dossier source, les préfixes et les chemins de fichiers."""
        self.csv_directory: str = self._resolve_isolated_csv_dir()
        raw_prefixes: str = self.parser.get("files", "csv_prefixes", fallback="")
        self.csv_prefixes: List[str] = [
            p.strip().lower() for p in raw_prefixes.split(",") if p.strip()
        ]
        self.encoding: str = self.parser.get(
            "files", "encoding", fallback="utf-8-sig"
        ).strip()
        for attr_name, ini_key, default_rel in self._PATH_DEFAULTS:
            setattr(
                self,
                attr_name,
                self._resolve_path("files", ini_key, default_rel),
            )
        raw_all_emails: str = self.parser.get(
            "files", "all_emails_file", fallback=""
        ).strip()
        self.all_emails_file: str = (
            self._resolve_path("files", "all_emails_file", raw_all_emails)
            if raw_all_emails
            else ""
        )

    def _init_formatting_and_rules(self) -> None:
        """Initialise les options de formatage et règles d'anonymisation."""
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
            "anonymizer",
            "ignored_domains",
            "gmail, yahoo, hotmail, outlook, orange, free, sfr, laposte, icloud",
        )
        self.all_ignored_domains_norm: Set[str] = set(self.ignored_domains)
        self.entity_prefixes: Set[str] = self._parse_csv_set(
            "anonymizer",
            "entity_prefixes",
            "cabinet, mairie, clinique, hopital, pharmacie, laboratoire, "
            "banque, sarl, sas",
        )
        self.all_entity_prefixes_norm: Set[str] = set(self.entity_prefixes)
        self.company_keywords: Set[str] = self._parse_csv_set(
            "anonymizer",
            "company_keywords",
            "immobilier, communication, conseil, assurance, banque, sante, services",
        )
        self.all_company_keywords_norm: Set[str] = set(self.company_keywords)

    def _init_lexicons(self) -> None:
        """Charge les référentiels lexicaux, lieux masqués et exclusions."""
        self.known_first_names: Set[str] = SharedCoreUtils.load_first_names_set(
            self.first_names_file
        )
        self.masked_locations: Set[str] = SharedCoreUtils.load_locations_set(
            self.locations_file
        )
        self.extra_locations: Set[str] = self._parse_csv_set(
            "anonymizer", "extra_locations", ""
        )
        self.masked_locations.update(self.extra_locations)
        self.all_excluded_locations_norm: Set[str] = (
            FrenchGeoCatalog.build_normalized_set(self.masked_locations)
        )
        self.surname_collisions: Set[str] = SharedCoreUtils.load_words_set(
            self.surname_collisions_file
        )
        self.excluded_words: Set[str] = SharedCoreUtils.load_words_set(
            self.excluded_words_file
        )
        self.domain_aliases: Dict[str, str] = self._load_domain_aliases()
        self.excluded_contact_identifiers, self.excluded_contact_labels = (
            ExcludedContactsStore(
                self.excluded_contacts_file, separator=self.separator
            ).load()
        )

    def load_overrides(self) -> Dict[str, Any]:
        """Charge les fusions (merges) et défusions (splits) depuis overrides_file."""
        return ContactOverridesStore(overrides_file=self.overrides_file).load()

    def is_contact_excluded(self, coordinate: str, label: str = "") -> bool:
        """Indique si une coordonnée ou un libellé figure dans les exclusions."""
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
            return list()
        matched: List[str] = list()
        for fname in sorted(os.listdir(self.csv_directory)):
            low: str = fname.lower()
            if not low.endswith((".csv", ".vcf")):
                continue
            if not self.csv_prefixes or any(
                low.startswith(p) for p in self.csv_prefixes
            ):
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
