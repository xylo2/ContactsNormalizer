# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module clean_exporter.py."""

from typing import Any, Dict, List, Optional, Set, Tuple
from contact_normalizer.clean_formats_writer import CleanContactsFormatsWriter
from contact_normalizer.clean_records_builder import CleanRecordsBuilder
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils


class CleanContactsExporter:
    """
    Exporte un carnet de contacts propre et dédoublonné au format Google Contacts
    CSV, Outlook CSV et vCard 3.0 (.vcf) avec métadonnées riches.
    """

    def __init__(self, config: ContactsConfig) -> None:
        """Initialise l'exporteur avec la configuration active."""
        self.config: ContactsConfig = config
        self._builder: CleanRecordsBuilder = CleanRecordsBuilder(config)

    @staticmethod
    def _normalize_id(value: str) -> str:
        """Normalise un identifiant (e-mail ou numéro de téléphone)."""
        return SharedCoreUtils.normalize_identifier(value)

    @staticmethod
    def _normalize_text(value: str) -> str:
        """Normalise un libellé texte pour comparaison insensible à la casse."""
        return SharedCoreUtils.normalize_compact_text(value)

    def _load_clean_rules(self) -> Dict[str, str]:
        """Charge toutes les correspondances valides (contacts.txt et manuels)."""
        return self._builder.load_clean_rules()

    def build_clean_records(self) -> List[Dict[str, Any]]:
        """Construit les fiches de contacts propres et fusionnées."""
        return self._builder.build_clean_records()

    def _collect_merged_records(self) -> List[Dict[str, Any]]:
        """Alias interne rétrocompatible vers build_clean_records."""
        return self._builder.build_clean_records()

    def export_records(
        self,
        records: List[Dict[str, Any]],
        target_path: str,
        fmt: str = "google_csv",
    ) -> int:
        """Exporte une liste de fiches vers google_csv, outlook_csv ou vcard."""
        fmt_low: str = fmt.strip().lower()
        if fmt_low == "outlook_csv":
            CleanContactsFormatsWriter.write_outlook_csv(records, target_path)
        elif fmt_low in {"vcard", "vcf"}:
            CleanContactsFormatsWriter.write_vcard_30(records, target_path)
        else:
            CleanContactsFormatsWriter.write_google_csv(records, target_path)
        return len(records)

    def export_csv(
        self,
        records: Optional[List[Dict[str, Any]]] = None,
        output_path: Optional[str] = None,
    ) -> Tuple[int, str]:
        """Génère le fichier CSV propre au format Google Contacts."""
        final_records: List[Dict[str, Any]] = (
            self.build_clean_records() if records is None else records
        )
        target_csv: str = output_path or self.config.clean_csv_output_file
        CleanContactsFormatsWriter.write_google_csv(final_records, target_csv)
        return len(final_records), target_csv

    def export_vcf(
        self,
        records: Optional[List[Dict[str, Any]]] = None,
        output_path: Optional[str] = None,
    ) -> Tuple[int, str]:
        """Génère le fichier vCard 3.0 (.vcf) propre."""
        final_records: List[Dict[str, Any]] = (
            self.build_clean_records() if records is None else records
        )
        target_vcf: str = output_path or self.config.clean_vcf_output_file
        CleanContactsFormatsWriter.write_vcard_30(final_records, target_vcf)
        return len(final_records), target_vcf

    def export_all(self) -> Tuple[int, str, str]:
        """Génère simultanément les exports propres Google CSV et vCard (.vcf)."""
        records: List[Dict[str, Any]] = self.build_clean_records()
        count, csv_p = self.export_csv(records=records)
        _, vcf_p = self.export_vcf(records=records)
        return count, csv_p, vcf_p

    @classmethod
    def _split_ui_identifiers(cls, raw_ids: List[Any]) -> Tuple[List[str], List[str]]:
        """Sépare et dédoublonne les e-mails et téléphones d'un élément GUI."""
        emails: List[str] = []
        phones: List[str] = []
        seen: Set[str] = set()
        for raw_id in raw_ids:
            val: str = str(raw_id).strip()
            norm: str = cls._normalize_id(val)
            if not val or not norm or norm in seen:
                continue
            if "@" in val:
                seen.add(norm)
                emails.append(val)
            elif SharedCoreUtils.normalize_phone_identifier(val):
                seen.add(norm)
                phones.append(val)
        return emails, phones

    def normalize_ui_items_to_records(
        self,
        items: List[Dict[str, Any]],
        allowed_decisions: Optional[Set[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Convertit les éléments GUI filtrés en fiches propres enrichies."""
        allowed: Set[str] = (
            {d.strip().lower() for d in allowed_decisions}
            if allowed_decisions is not None
            else {"keep"}
        )
        _, meta_by_key = self._builder._collect_source_index()
        records: List[Dict[str, Any]] = []
        for item in items:
            decision: str = str(item.get("decision") or "").strip().lower()
            if (decision and decision not in allowed) or (
                not decision and not item.get("selected", True)
            ):
                continue
            display_name: str = str(item.get("display_name") or "").strip()
            if not display_name:
                continue
            alias: str = str(item.get("alias") or display_name).strip()
            emails, phones = self._split_ui_identifiers(item.get("identifiers", []))
            first_name, last_name = CleanRecordsBuilder.split_full_name(
                display_name, alias
            )
            rec: Dict[str, Any] = {
                "first_name": first_name,
                "last_name": last_name,
                "full_name": display_name,
                "display_name": display_name,
                "alias": alias,
                "emails": emails,
                "phones": phones,
            }
            self._builder.enrich_record_from_sources(rec, meta_by_key)
            records.append(rec)

        records.sort(key=lambda r: self._normalize_text(r["full_name"]))
        return records
