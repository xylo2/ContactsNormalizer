# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Export nominatif nettoyé et dédoublonné (CSV Google, CSV Outlook & vCard .vcf)."""

import csv
import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.csv_reader import GoogleContactsReader
from contact_normalizer.text_utils import ContactTextUtils
from contact_normalizer.vcard_reader import VCardContactsReader


class CleanContactsExporter:
    """
    Consolide les carnets CSV et vCard, applique les surcharges manuelles
    (merges/splits), filtre les exclusions et exporte en CSV Google Contacts,
    CSV Outlook (;) ou vCard 3.0 (.vcf).
    """

    GOOGLE_CSV_HEADERS: Tuple[str, ...] = (
        "Name", "Given Name", "Family Name",
        "E-mail 1 - Type", "E-mail 1 - Value",
        "E-mail 2 - Type", "E-mail 2 - Value",
        "Phone 1 - Type", "Phone 1 - Value",
        "Phone 2 - Type", "Phone 2 - Value",
        "Organization 1 - Name",
    )
    OUTLOOK_CSV_HEADERS: Tuple[str, ...] = (
        "Nom complet", "Prénom", "Nom",
        "Adresse de messagerie", "Adresse de messagerie 2",
        "Téléphone mobile", "Autre téléphone",
        "Société",
    )

    def __init__(self, config: ContactsConfig) -> None:
        """Initialise l'exportateur avec la configuration active."""
        self.config: ContactsConfig = config
        self.csv_reader: GoogleContactsReader = GoogleContactsReader(config=config)
        self.vcf_reader: VCardContactsReader = VCardContactsReader(config=config)

    @staticmethod
    def _normalize_coord_key(raw_coord: str) -> str:
        """Canonise un e-mail ou un téléphone pour comparaison avec overrides."""
        clean: str = raw_coord.lstrip("* ").strip()
        if not clean:
            return ""
        if "@" in clean:
            return SharedCoreUtils.normalize_email_alias(clean, lowercase=True)
        return SharedCoreUtils.normalize_phone_identifier(clean) or clean
    def _split_clean_identity(self, clean_full_name: str) -> Tuple[str, str, str]:
        """Décompose un libellé corrigé en (Prénom, Nom, Organisation)."""
        cleaned: str = clean_full_name.strip()
        if not cleaned:
            return "", "", ""

        is_org: bool = ContactTextUtils.is_non_person_entity(
            cleaned, "", self.config.entity_prefixes,
            self.config.company_keywords, self.csv_reader.frequent_first_names,
        )
        if is_org:
            return "", "", ContactTextUtils.format_entity_label(cleaned)

        org_match = re.match(r"^(.*?)\s*\(([^)]+)\)\s*$", cleaned)
        org_name: str = ""
        person_part: str = cleaned
        if org_match:
            person_part = org_match.group(1).strip()
            org_name = org_match.group(2).strip()

        if " " in person_part:
            first_part, last_part = person_part.rsplit(" ", 1)
            return first_part.strip(), last_part.strip(), org_name
        return person_part, "", org_name

    def _build_override_lookups(
        self,
    ) -> Tuple[Dict[str, str], Dict[str, str]]:
        """Construit les tables (coord_norm -> nom_split, coord_ou_nom -> nom_merge)."""
        overrides: Dict[str, Any] = self.config.load_overrides()
        split_by_coord: Dict[str, str] = {}
        for raw_k, sp_info in overrides.get("splits", {}).items():
            if not isinstance(sp_info, dict):
                continue
            disp: str = str(sp_info.get("display_name") or "").strip()
            ident_v: str = str(sp_info.get("identifier") or raw_k).strip()
            nk: str = self._normalize_coord_key(ident_v)
            if nk and disp:
                split_by_coord[nk] = disp

        merge_by_key: Dict[str, str] = {}
        for m_key, m_info in overrides.get("merges", {}).items():
            if not isinstance(m_info, dict):
                continue
            disp = str(m_info.get("display_name") or "").strip()
            if not disp:
                continue
            merge_by_key[ContactTextUtils.normalize_text(m_key)] = disp
            for raw_id in m_info.get("identifiers", []):
                nk = self._normalize_coord_key(str(raw_id))
                if nk:
                    merge_by_key[nk] = disp
                merge_by_key[ContactTextUtils.normalize_text(str(raw_id))] = disp
        return split_by_coord, merge_by_key
    def _resolve_target_identity(
        self,
        raw_coord: str,
        raw_name: str,
        split_by_coord: Dict[str, str],
        merge_by_key: Dict[str, str],
    ) -> str:
        """Applique les surcharges splits puis merges à une paire (coordonnée, nom)."""
        coord_key: str = self._normalize_coord_key(raw_coord)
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
        split_by_coord, merge_by_key = self._build_override_lookups()
        records_by_key: Dict[str, Dict[str, object]] = {}
        ordered_keys: List[str] = []

        for file_path in self.config.get_csv_files():
            if not os.path.exists(file_path):
                continue
            pairs = (
                self.vcf_reader.parse_file(file_path)
                if file_path.lower().endswith(".vcf")
                else self.csv_reader.parse_file(file_path)
            )
            for raw_coord, clean_full_name in pairs:
                display_name: str = self._resolve_target_identity(
                    raw_coord, clean_full_name, split_by_coord, merge_by_key
                )
                if not display_name or self.config.is_contact_excluded(raw_coord, display_name):
                    continue
                norm_key: str = ContactTextUtils.normalize_text(display_name)
                if not norm_key:
                    continue
                if norm_key not in records_by_key:
                    first_n, last_n, org_n = self._split_clean_identity(display_name)
                    records_by_key[norm_key] = {
                        "display_name": display_name,
                        "first_name": first_n,
                        "last_name": last_n,
                        "org_name": org_n,
                        "emails": [],
                        "seen_emails": set(),
                        "phones": [],
                        "seen_phones": set(),
                    }
                    ordered_keys.append(norm_key)
                self._append_coord_to_record(records_by_key[norm_key], raw_coord)

        sorted_keys: List[str] = sorted(
            ordered_keys,
            key=lambda k: (
                str(records_by_key[k]["last_name"]).lower(),
                str(records_by_key[k]["first_name"]).lower(),
                str(records_by_key[k]["display_name"]).lower(),
            ),
        )
        return [records_by_key[k] for k in sorted_keys]
    @staticmethod
    def _append_coord_to_record(rec: Dict[str, object], raw_coord: str) -> None:
        """Ajoute un e-mail ou un téléphone canonisé sans doublon à une fiche."""
        coord: str = raw_coord.strip()
        if not coord:
            return
        if "@" in coord:
            norm_mail: str = SharedCoreUtils.normalize_email_alias(coord, lowercase=True)
            seen_e: Set[str] = rec["seen_emails"]  # type: ignore[assignment]
            if norm_mail and norm_mail not in seen_e:
                seen_e.add(norm_mail)
                emails_list: List[str] = rec["emails"]  # type: ignore[assignment]
                emails_list.append(norm_mail)
        else:
            norm_tel: str = SharedCoreUtils.normalize_phone_identifier(coord) or coord
            seen_p: Set[str] = rec["seen_phones"]  # type: ignore[assignment]
            if norm_tel and norm_tel not in seen_p:
                seen_p.add(norm_tel)
                phones_list: List[str] = rec["phones"]  # type: ignore[assignment]
                phones_list.append(norm_tel)

    @staticmethod
    def _escape_vcard_text(value: str) -> str:
        """Échappe les caractères spéciaux vCard 3.0 (virgule, point-virgule, antislash)."""
        escaped: str = value.replace("\\", "\\\\")
        escaped = escaped.replace(";", "\\;").replace(",", "\\,")
        return escaped.replace("\r\n", " ").replace("\n", " ").strip()

    def export_google_csv(self, records: List[Dict[str, object]], target_path: str) -> int:
        """Écrit le carnet corrigé au format CSV Google Contacts (UTF-8 avec BOM)."""
        parent_dir: str = os.path.dirname(os.path.abspath(target_path))
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)
        with open(target_path, mode="w", encoding="utf-8-sig", newline="") as f_csv:
            writer = csv.writer(f_csv)
            writer.writerow(self.GOOGLE_CSV_HEADERS)
            for rec in records:
                emails: List[str] = rec["emails"]  # type: ignore[assignment]
                phones: List[str] = rec["phones"]  # type: ignore[assignment]
                e1: str = next(iter(emails), "")
                e2: str = emails[1] if len(emails) > 1 else ""
                p1: str = next(iter(phones), "")
                p2: str = phones[1] if len(phones) > 1 else ""
                writer.writerow([
                    str(rec["display_name"]), str(rec["first_name"]), str(rec["last_name"]),
                    "Home" if e1 else "", e1, "Other" if e2 else "", e2,
                    "Mobile" if p1 else "", p1, "Other" if p2 else "", p2,
                    str(rec["org_name"]),
                ])
        return len(records)

    def export_outlook_csv(self, records: List[Dict[str, object]], target_path: str) -> int:
        """Écrit le carnet corrigé au format CSV Outlook / Excel (point-virgule UTF-8 BOM)."""
        parent_dir: str = os.path.dirname(os.path.abspath(target_path))
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)
        with open(target_path, mode="w", encoding="utf-8-sig", newline="") as f_csv:
            writer = csv.writer(f_csv, delimiter=";")
            writer.writerow(self.OUTLOOK_CSV_HEADERS)
            for rec in records:
                emails: List[str] = rec["emails"]  # type: ignore[assignment]
                phones: List[str] = rec["phones"]  # type: ignore[assignment]
                writer.writerow([
                    str(rec["display_name"]), str(rec["first_name"]), str(rec["last_name"]),
                    next(iter(emails), ""), emails[1] if len(emails) > 1 else "",
                    next(iter(phones), ""), phones[1] if len(phones) > 1 else "",
                    str(rec["org_name"]),
                ])
        return len(records)
    def export_vcard(self, records: List[Dict[str, object]], target_path: str) -> int:
        """Écrit le carnet corrigé au format vCard 3.0 UTF-8 (.vcf)."""
        lines: List[str] = []
        for rec in records:
            fn_val: str = self._escape_vcard_text(str(rec["display_name"]))
            last_val: str = self._escape_vcard_text(str(rec["last_name"]))
            first_val: str = self._escape_vcard_text(str(rec["first_name"]))
            org_val: str = self._escape_vcard_text(str(rec["org_name"]))
            emails: List[str] = rec["emails"]  # type: ignore[assignment]
            phones: List[str] = rec["phones"]  # type: ignore[assignment]
            lines.extend([
                "BEGIN:VCARD", "VERSION:3.0",
                f"N:{last_val};{first_val};;;",
                f"FN:{fn_val}",
            ])
            if org_val:
                lines.append(f"ORG:{org_val}")
            for idx, phone in enumerate(phones):
                lines.append(f"TEL;TYPE={'CELL' if idx == 0 else 'VOICE'}:{phone}")
            for mail in emails:
                lines.append(f"EMAIL;TYPE=INTERNET:{mail}")
            lines.append("END:VCARD")
        content: str = "\n".join(lines) + ("\n" if lines else "")
        SharedCoreUtils.atomic_write_text(target_path, content, encoding="utf-8")
        return len(records)

    def normalize_ui_items_to_records(
        self, items: List[Dict[str, Any]], allowed_decisions: Optional[Set[str]] = None
    ) -> List[Dict[str, object]]:
        """Convertit une liste de fiches GUI tri-state filtrées en enregistrements d'export."""
        allowed: Set[str] = allowed_decisions or {"keep", "undecided"}
        records: List[Dict[str, object]] = []
        for item in items:
            dec: str = str(item.get("decision") or ("keep" if item.get("selected", True) else "ignore"))
            if dec not in allowed:
                continue
            disp: str = str(item.get("display_name") or "").strip()
            if not disp:
                continue
            first_n, last_n, org_n = self._split_clean_identity(disp)
            rec: Dict[str, object] = {
                "display_name": disp,
                "first_name": first_n,
                "last_name": last_n,
                "org_name": org_n,
                "emails": [],
                "seen_emails": set(),
                "phones": [],
                "seen_phones": set(),
            }
            for raw_id in item.get("identifiers", []):
                self._append_coord_to_record(rec, str(raw_id))
            records.append(rec)
        return records

    def export_records(
        self,
        records: List[Dict[str, object]],
        target_path: str,
        fmt: str = "google_csv",
    ) -> int:
        """Exporte une liste d'enregistrements vers le format demandé ('google_csv', 'outlook_csv', 'vcard')."""
        if fmt == "vcard":
            return self.export_vcard(records, target_path)
        if fmt == "outlook_csv":
            return self.export_outlook_csv(records, target_path)
        return self.export_google_csv(records, target_path)

    def export_all(self) -> Tuple[int, str, str]:
        """Génère les exports nettoyés CSV Google Contacts et vCard (.vcf)."""
        records: List[Dict[str, object]] = self._collect_merged_records()
        csv_out: str = self.config.clean_csv_output_file
        vcf_out: str = self.config.clean_vcf_output_file
        self.export_google_csv(records, csv_out)
        self.export_vcard(records, vcf_out)
        return len(records), csv_out, vcf_out
