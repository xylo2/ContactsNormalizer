# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module clean_records_builder.py."""

import os
import re
from typing import Any, Dict, List, Set, Tuple
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.source_records_index import SourceRecordsIndex


class CleanRecordsBuilder:
    """
    Construit les fiches de contacts propres et dédoublonnées avec leurs
    métadonnées riches (société, fonction, anniversaire, adresse, notes, site).
    """

    def __init__(self, config: ContactsConfig) -> None:
        """Initialise le constructeur de fiches avec la configuration active."""
        self.config: ContactsConfig = config
        self._source_index: SourceRecordsIndex = SourceRecordsIndex(config)

    @staticmethod
    def split_full_name(full_name: str, alias: str) -> Tuple[str, str]:
        """Sépare un nom complet en (Prénom, Nom de famille)."""
        clean_full: str = full_name.strip()
        clean_alias: str = alias.strip()
        if not clean_full:
            return "", ""

        if clean_alias and clean_alias != clean_full:
            parts_alias: List[str] = clean_alias.split()
            if len(parts_alias) >= 2 and re.match(
                r"^[A-ZÉÈÊËÀÂÄÎÏÔÖÙÛÜÇ][a-zA-ZÉÈÊËÀÂÄÎÏÔÖÙÛÜÇ\.\-0-9]*$",
                parts_alias[-1],
            ):
                prefix_first: str = " ".join(parts_alias[:-1]).strip()
                if prefix_first and clean_full.lower().startswith(prefix_first.lower()):
                    rest: str = clean_full[len(prefix_first) :].strip()
                    if rest:
                        return clean_full[: len(prefix_first)].strip(), rest

        tokens: List[str] = clean_full.split()
        if len(tokens) == 1:
            return tokens[0], ""
        return " ".join(tokens[:-1]), tokens[-1]

    def load_clean_rules(self) -> Dict[str, str]:
        """Charge toutes les correspondances valides (contacts.txt et manuels)."""
        rules: Dict[str, str] = {}
        for path in (
            self.config.inverted_output_file,
            self.config.manual_contacts_file,
        ):
            if not path or not os.path.exists(path):
                continue
            with open(path, "r", encoding="utf-8") as f:
                for raw_line in f:
                    line: str = raw_line.strip()
                    if (
                        not line
                        or line.startswith("#")
                        or self.config.separator not in line
                    ):
                        continue
                    left, right = line.split(self.config.separator, 1)
                    key: str = left.strip()
                    alias: str = right.strip()
                    if not key or not alias:
                        continue
                    if self.config.is_contact_excluded(key, label=alias):
                        continue
                    rules[key] = alias
        return rules

    def _collect_source_index(
        self,
    ) -> Tuple[List[Tuple[str, str]], Dict[str, Dict[str, str]]]:
        """Construit les paires (coord, nom) et l'index des métadonnées riches."""
        return self._source_index.collect_index()

    def _apply_overrides_to_rules(
        self,
        clean_rules: Dict[str, str],
        source_pairs: List[Tuple[str, str]],
    ) -> Set[str]:
        """Complète clean_rules et retourne les alias normalisés issus d'un split."""
        if not clean_rules:
            for coord, full_name in source_pairs:
                clean_rules[coord] = full_name
        split_aliases: Set[str] = set()
        overrides: Dict[str, Any] = self.config.load_overrides()
        for sp in overrides.get("splits", {}).values():
            iv: str = str(sp.get("identifier") or "").strip()
            av: str = str(sp.get("display_name") or sp.get("alias") or "").strip()
            if iv and av:
                clean_rules[iv] = av
                split_aliases.add(SharedCoreUtils.normalize_compact_text(av))
        for mi in overrides.get("merges", {}).values():
            av = str(mi.get("display_name") or mi.get("alias") or "").strip()
            if av:
                clean_rules[av] = av
            for iv in mi.get("identifiers", list()):
                if str(iv).strip() and av:
                    clean_rules[str(iv).strip()] = av
        return split_aliases

    def _build_canonical_names(
        self, clean_rules: Dict[str, str], source_pairs: List[Tuple[str, str]]
    ) -> Dict[str, str]:
        """Associe chaque identifiant/alias normalisé à son nom complet."""
        canonical: Dict[str, str] = {}
        for key, alias in clean_rules.items():
            if "@" not in key and not SharedCoreUtils.normalize_phone_identifier(key):
                canonical.setdefault(SharedCoreUtils.normalize_compact_text(alias), key)
        for coord, full_name in source_pairs:
            norm_c: str = SharedCoreUtils.normalize_identifier(coord)
            if norm_c and full_name:
                canonical.setdefault(norm_c, full_name)
                if coord in clean_rules:
                    norm_al: str = SharedCoreUtils.normalize_compact_text(
                        clean_rules[coord]
                    )
                    canonical.setdefault(norm_al, full_name)
        return canonical

    def _group_rules_by_alias(
        self,
        clean_rules: Dict[str, str],
        canonical_by_norm_id: Dict[str, str],
    ) -> Dict[str, Dict[str, Any]]:
        """Regroupe e-mails, téléphones et libellés par alias normalisé."""
        grouped: Dict[str, Dict[str, Any]] = {}
        for key, alias in clean_rules.items():
            norm_alias: str = SharedCoreUtils.normalize_compact_text(alias)
            if not norm_alias:
                continue
            entry = grouped.setdefault(
                norm_alias,
                {"alias": alias, "full_name": "", "emails": list(), "phones": list()},
            )
            norm_k: str = SharedCoreUtils.normalize_identifier(key)
            if "@" in key:
                norm_mail = SharedCoreUtils.normalize_email_alias(
                    key, lowercase=self.config.lowercase_emails
                )
                if norm_mail not in entry["emails"]:
                    entry["emails"].append(norm_mail)
                if not entry["full_name"] and norm_k in canonical_by_norm_id:
                    entry["full_name"] = canonical_by_norm_id[norm_k]
            elif SharedCoreUtils.normalize_phone_identifier(key):
                norm_ph = SharedCoreUtils.normalize_phone_identifier(key) or re.sub(
                    r"\s+", "", key
                )
                if norm_ph not in entry["phones"]:
                    entry["phones"].append(norm_ph)
                if not entry["full_name"] and norm_k in canonical_by_norm_id:
                    entry["full_name"] = canonical_by_norm_id[norm_k]
            elif not entry["full_name"]:
                entry["full_name"] = key
        return grouped

    def enrich_record_from_sources(
        self,
        record: Dict[str, Any],
        meta_by_key: Dict[str, Dict[str, str]],
    ) -> None:
        """Enrichit une fiche avec les métadonnées riches des sources."""
        lookup_keys: List[str] = [
            SharedCoreUtils.normalize_compact_text(str(record.get("full_name") or ""))
        ] + [
            SharedCoreUtils.normalize_identifier(str(c))
            for c in record.get("emails", list()) + record.get("phones", list())
        ]
        for lk in lookup_keys:
            if lk and lk in meta_by_key:
                SourceRecordsIndex.merge_rich_meta(record, meta_by_key[lk])

    def build_clean_records(self) -> List[Dict[str, Any]]:
        """Construit les fiches de contacts propres et fusionnées."""
        clean_rules: Dict[str, str] = self.load_clean_rules()
        source_pairs, meta_by_key = self._collect_source_index()
        split_aliases: Set[str] = self._apply_overrides_to_rules(
            clean_rules, source_pairs
        )
        if not clean_rules:
            return list()
        canonical_by_norm_id: Dict[str, str] = self._build_canonical_names(
            clean_rules, source_pairs
        )
        grouped: Dict[str, Dict[str, Any]] = self._group_rules_by_alias(
            clean_rules, canonical_by_norm_id
        )
        records: List[Dict[str, Any]] = list()
        for norm_alias, data in grouped.items():
            full_name: str = (
                data["full_name"]
                or canonical_by_norm_id.get(norm_alias)
                or data["alias"]
            )
            display_name: str = (
                data["alias"] if norm_alias in split_aliases else full_name
            )
            first_name, last_name = self.split_full_name(full_name, data["alias"])
            rec: Dict[str, Any] = {
                "first_name": first_name,
                "last_name": last_name,
                "full_name": full_name,
                "display_name": display_name,
                "alias": data["alias"],
                "emails": data["emails"],
                "phones": data["phones"],
            }
            self.enrich_record_from_sources(rec, meta_by_key)
            records.append(rec)
        records.sort(
            key=lambda r: SharedCoreUtils.normalize_compact_text(r["full_name"])
        )
        return records
