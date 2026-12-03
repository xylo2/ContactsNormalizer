# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Export nominatif nettoyé et dédoublonné (CSV Google, CSV Outlook & vCard .vcf)."""

from typing import Any, Dict, List, Optional, Set, Tuple
from contact_normalizer.clean_formats_writer import CleanFormatsWriter
from contact_normalizer.clean_records_builder import CleanRecordsBuilder
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.csv_reader import GoogleContactsReader
from contact_normalizer.text_utils import ContactTextUtils
from contact_normalizer.vcard_reader import VCardContactsReader


class CleanContactsExporter:
    """
    Consolide les carnets CSV et vCard, applique les surcharges manuelles
    (merges/splits), filtre les exclusions et exporte en CSV Google Contacts,
    CSV Outlook (;) ou vCard 3.0 (.vcf) avec métadonnées complètes.
    """

    GOOGLE_CSV_HEADERS: Tuple[str, ...] = CleanFormatsWriter.GOOGLE_CSV_HEADERS
    OUTLOOK_CSV_HEADERS: Tuple[str, ...] = CleanFormatsWriter.OUTLOOK_CSV_HEADERS
    EXTRA_FIELDS: Tuple[str, ...] = CleanRecordsBuilder.EXTRA_FIELDS

    def __init__(self, config: ContactsConfig) -> None:
        """Initialise l'exportateur avec la configuration active."""
        self.config: ContactsConfig = config
        self.csv_reader: GoogleContactsReader = GoogleContactsReader(config=config)
        self.vcf_reader: VCardContactsReader = VCardContactsReader(config=config)
        self._builder: CleanRecordsBuilder = CleanRecordsBuilder(
            config=config, csv_reader=self.csv_reader, vcf_reader=self.vcf_reader
        )

    def _resolve_target_identity(
        self, raw_coord: str, raw_name: str,
        split_by_coord: Dict[str, str], merge_by_key: Dict[str, str],
    ) -> str:
        """Applique les surcharges splits puis merges à une paire (coordonnée, nom)."""
        coord_key: str = CleanRecordsBuilder.normalize_coord_key(raw_coord)
        if coord_key in split_by_coord:
            return split_by_coord[coord_key]
        if coord_key in merge_by_key:
            return merge_by_key[coord_key]
        norm_name: str = ContactTextUtils.normalize_text(raw_name)
        if norm_name in merge_by_key:
            return merge_by_key[norm_name]
        return raw_name.strip()
    def _collect_merged_records(self) -> List[Dict[str, object]]:
        """Lit CSV/vCard, applique exclusions et overrides, et fusionne par identité."""
        split_by_coord, merge_by_key = self._builder.build_override_lookups()
        records_by_key: Dict[str, Dict[str, object]] = {}
        ordered_keys: List[str] = []

        for file_path in self.config.get_csv_files():
            for coords, clean_full_name, extras in self._builder.iter_source_rows_with_pairs(file_path):
                for raw_coord in coords:
                    display_name: str = self._resolve_target_identity(
                        raw_coord, clean_full_name, split_by_coord, merge_by_key
                    )
                    if not display_name or self.config.is_contact_excluded(raw_coord, display_name):
                        continue
                    norm_key: str = ContactTextUtils.normalize_text(display_name)
                    if not norm_key:
                        continue
                    if norm_key not in records_by_key:
                        records_by_key[norm_key] = self._builder.new_empty_record(display_name)
                        ordered_keys.append(norm_key)
                    rec = records_by_key[norm_key]
                    CleanRecordsBuilder.append_coord_to_record(rec, raw_coord)
                    CleanRecordsBuilder.merge_extras_into_record(rec, extras)

        sorted_keys: List[str] = sorted(
            ordered_keys,
            key=lambda k: (
                str(records_by_key[k]["last_name"]).lower(),
                str(records_by_key[k]["first_name"]).lower(),
                str(records_by_key[k]["display_name"]).lower(),
            ),
        )
        return [records_by_key[k] for k in sorted_keys]

    def _build_source_extras_index(self) -> Dict[str, Dict[str, str]]:
        """Indexe les métadonnées riches des carnets sources par coordonnée et nom."""
        by_key: Dict[str, Dict[str, str]] = {}
        for file_path in self.config.get_csv_files():
            for coords, identity, extras in self._builder.iter_source_rows_with_pairs(file_path):
                norm_id: str = ContactTextUtils.normalize_text(identity)
                if norm_id:
                    by_key.setdefault(norm_id, {}).update({k: v for k, v in extras.items() if v})
                for c in coords:
                    nk: str = CleanRecordsBuilder.normalize_coord_key(c)
                    if nk:
                        by_key.setdefault(nk, {}).update({k: v for k, v in extras.items() if v})
        return by_key

    def normalize_ui_items_to_records(
        self, items: List[Dict[str, Any]], allowed_decisions: Optional[Set[str]] = None
    ) -> List[Dict[str, object]]:
        """Convertit les fiches GUI tri-state en enregistrements enrichis depuis les carnets."""
        allowed: Set[str] = allowed_decisions or {"keep", "undecided"}
        extras_index: Dict[str, Dict[str, str]] = self._build_source_extras_index()
        records: List[Dict[str, object]] = []
        for item in items:
            dec: str = str(item.get("decision") or ("keep" if item.get("selected", True) else "ignore"))
            disp: str = str(item.get("display_name") or "").strip()
            if dec not in allowed or not disp:
                continue
            rec: Dict[str, object] = self._builder.new_empty_record(disp)
            norm_disp: str = ContactTextUtils.normalize_text(disp)
            if norm_disp in extras_index:
                CleanRecordsBuilder.merge_extras_into_record(rec, extras_index[norm_disp])
            for raw_id in item.get("identifiers", []):
                id_s: str = str(raw_id)
                CleanRecordsBuilder.append_coord_to_record(rec, id_s)
                nk: str = CleanRecordsBuilder.normalize_coord_key(id_s)
                if nk in extras_index:
                    CleanRecordsBuilder.merge_extras_into_record(rec, extras_index[nk])
            records.append(rec)
        return records

    def export_google_csv(self, records: List[Dict[str, object]], target_path: str) -> int:
        """Écrit le carnet corrigé au format CSV Google Contacts (UTF-8 avec BOM)."""
        return CleanFormatsWriter.write_google_csv(records, target_path)

    def export_outlook_csv(self, records: List[Dict[str, object]], target_path: str) -> int:
        """Écrit le carnet corrigé au format CSV Outlook / Excel (point-virgule UTF-8 BOM)."""
        return CleanFormatsWriter.write_outlook_csv(records, target_path)

    def export_vcard(self, records: List[Dict[str, object]], target_path: str) -> int:
        """Écrit le carnet corrigé au format vCard 3.0 UTF-8 (.vcf)."""
        return CleanFormatsWriter.write_vcard(records, target_path)

    def export_records(
        self, records: List[Dict[str, object]], target_path: str, fmt: str = "google_csv",
    ) -> int:
        """Exporte une liste d'enregistrements vers le format demandé."""
        if fmt == "vcard":
            return CleanFormatsWriter.write_vcard(records, target_path)
        if fmt == "outlook_csv":
            return CleanFormatsWriter.write_outlook_csv(records, target_path)
        return CleanFormatsWriter.write_google_csv(records, target_path)

    def export_all(self) -> Tuple[int, str, str]:
        """Génère les exports nettoyés CSV Google Contacts et vCard (.vcf)."""
        records: List[Dict[str, object]] = self._collect_merged_records()
        csv_out: str = self.config.clean_csv_output_file
        vcf_out: str = self.config.clean_vcf_output_file
        CleanFormatsWriter.write_google_csv(records, csv_out)
        CleanFormatsWriter.write_vcard(records, vcf_out)
        return len(records), csv_out, vcf_out
