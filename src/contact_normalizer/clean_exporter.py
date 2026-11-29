# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Export nominatif nettoyé et dédoublonné (CSV Google Contacts & vCard .vcf)."""

import csv
import os
import re
from typing import Dict, List, Set, Tuple
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.csv_reader import GoogleContactsReader
from contact_normalizer.text_utils import ContactTextUtils
from contact_normalizer.vcard_reader import VCardContactsReader


class CleanContactsExporter:
    """
    Consolide les carnets CSV et vCard, corrige les noms/prénoms, fusionne
    les coordonnées d'une même personne (téléphones + e-mails) et exporte
    des fichiers propres prêts à réimporter dans Google Contacts ou sur mobile.
    """

    GOOGLE_CSV_HEADERS: Tuple[str, ...] = (
        "Name",
        "Given Name",
        "Family Name",
        "E-mail 1 - Type",
        "E-mail 1 - Value",
        "E-mail 2 - Type",
        "E-mail 2 - Value",
        "Phone 1 - Type",
        "Phone 1 - Value",
        "Phone 2 - Type",
        "Phone 2 - Value",
        "Organization 1 - Name",
    )

    def __init__(self, config: ContactsConfig) -> None:
        self.config: ContactsConfig = config
        self.csv_reader: GoogleContactsReader = GoogleContactsReader(config=config)
        self.vcf_reader: VCardContactsReader = VCardContactsReader(config=config)

    @staticmethod
    def _contains_digit(text: str) -> bool:
        """Indique si la chaîne contient au moins un chiffre."""
        for character in text:
            if character.isdigit():
                return True
        return False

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
    def _collect_merged_records(self) -> List[Dict[str, object]]:
        """Lit tous les CSV/vCard, filtre les exclusions, corrige et fusionne par identité."""
        records_by_key: Dict[str, Dict[str, object]] = {}
        ordered_keys: List[str] = []

        for file_path in self.config.get_csv_files():
            if not os.path.exists(file_path):
                continue
            if file_path.lower().endswith(".vcf"):
                pairs = self.vcf_reader.parse_file(file_path)
            else:
                pairs = self.csv_reader.parse_file(file_path)

            for raw_coord, clean_full_name in pairs:
                display_name: str = clean_full_name.strip()
                if not display_name:
                    continue
                if self.config.is_contact_excluded(raw_coord, display_name):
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

                rec = records_by_key[norm_key]
                coord: str = raw_coord.strip()
                if not coord:
                    continue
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
                e1: str = emails[0] if len(emails) > 0 else ""
                e2: str = emails[1] if len(emails) > 1 else ""
                p1: str = phones[0] if len(phones) > 0 else ""
                p2: str = phones[1] if len(phones) > 1 else ""
                writer.writerow([
                    str(rec["display_name"]),
                    str(rec["first_name"]),
                    str(rec["last_name"]),
                    "Home" if e1 else "",
                    e1,
                    "Other" if e2 else "",
                    e2,
                    "Mobile" if p1 else "",
                    p1,
                    "Other" if p2 else "",
                    p2,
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

            lines.append("BEGIN:VCARD")
            lines.append("VERSION:3.0")
            lines.append(f"N:{last_val};{first_val};;;")
            lines.append(f"FN:{fn_val}")
            if org_val:
                lines.append(f"ORG:{org_val}")
            for idx, phone in enumerate(phones):
                tel_type: str = "CELL" if idx == 0 else "VOICE"
                lines.append(f"TEL;TYPE={tel_type}:{phone}")
            for mail in emails:
                lines.append(f"EMAIL;TYPE=INTERNET:{mail}")
            lines.append("END:VCARD")

        content: str = "\n".join(lines) + ("\n" if lines else "")
        SharedCoreUtils.atomic_write_text(target_path, content, encoding="utf-8")
        return len(records)

    def export_all(self) -> Tuple[int, str, str]:
        """Génère les exports nettoyés CSV Google Contacts et vCard (.vcf)."""
        records: List[Dict[str, object]] = self._collect_merged_records()
        csv_out: str = self.config.clean_csv_output_file
        vcf_out: str = self.config.clean_vcf_output_file
        self.export_google_csv(records, csv_out)
        self.export_vcard(records, vcf_out)
        return len(records), csv_out, vcf_out
