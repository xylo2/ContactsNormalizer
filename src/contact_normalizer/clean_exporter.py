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
    CSV Outlook (;) ou vCard 3.0 (.vcf) avec métadonnées complètes.
    """

    GOOGLE_CSV_HEADERS: Tuple[str, ...] = (
        "Name", "Given Name", "Family Name",
        "E-mail 1 - Type", "E-mail 1 - Value",
        "E-mail 2 - Type", "E-mail 2 - Value",
        "Phone 1 - Type", "Phone 1 - Value",
        "Phone 2 - Type", "Phone 2 - Value",
        "Organization 1 - Name", "Organization 1 - Title",
        "Birthday", "Address 1 - Type", "Address 1 - Formatted",
        "Notes", "Website 1 - Type", "Website 1 - Value",
    )
    OUTLOOK_CSV_HEADERS: Tuple[str, ...] = (
        "Nom complet", "Prénom", "Nom",
        "Adresse de messagerie", "Adresse de messagerie 2",
        "Téléphone mobile", "Autre téléphone",
        "Société", "Fonction", "Date de naissance",
        "Adresse postale", "Notes", "Page Web",
    )
    EXTRA_FIELDS: Tuple[str, ...] = (
        "org_name", "title", "birthday", "address", "notes", "website"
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

    @staticmethod
    def _extract_row_extras(row: Dict[str, str]) -> Dict[str, str]:
        """Extrait anniversaire, adresse postale, notes, société, fonction et site web."""
        get_f = GoogleContactsReader._get_first_non_empty_field
        addr: str = get_f(
            row,
            ("Address 1 - Formatted", "Adresse postale", "Address", "Adresse"),
        )
        if not addr:
            parts: List[str] = [
                get_f(row, ("Address 1 - Street", "Rue", "Street")),
                get_f(row, ("Address 1 - Postal Code", "Code postal", "Postal Code")),
                get_f(row, ("Address 1 - City", "Ville", "City")),
                get_f(row, ("Address 1 - Country", "Pays", "Country")),
            ]
            addr = ", ".join(p for p in parts if p)
        return {
            "org_name": get_f(row, ("Organization 1 - Name", "Société", "Company", "Organization")),
            "title": get_f(row, ("Organization 1 - Title", "Fonction", "Job Title", "Title")),
            "birthday": get_f(row, ("Birthday", "Date de naissance", "Anniversaire")),
            "address": addr,
            "notes": get_f(row, ("Notes", "Note", "Remarques")),
            "website": get_f(row, ("Website 1 - Value", "Page Web", "Website", "URL")),
        }

    @classmethod
    def _merge_extras_into_record(
        cls, rec: Dict[str, object], extras: Dict[str, str]
    ) -> None:
        """Complète les champs riches d'une fiche sans écraser les valeurs déjà présentes."""
        for key in cls.EXTRA_FIELDS:
            new_val: str = str(extras.get(key) or "").strip()
            if not new_val:
                continue
            cur_val: str = str(rec.get(key) or "").strip()
            if not cur_val:
                rec[key] = new_val
            elif key == "notes" and new_val not in cur_val:
                rec[key] = f"{cur_val} | {new_val}"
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

    def _iter_source_rows_with_pairs(
        self, file_path: str
    ) -> List[Tuple[List[str], str, Dict[str, str]]]:
        """Lit un fichier CSV ou vCard et retourne (coordonnées, identité, extras)."""
        if not os.path.exists(file_path):
            return []
        raw_rows: List[Dict[str, str]] = []
        if file_path.lower().endswith(".vcf"):
            raw_rows = self.vcf_reader.parse_file_rows(file_path)
        else:
            with open(file_path, mode="r", encoding=self.config.encoding, newline="") as f_c:
                sample: str = f_c.read(4096)
                f_c.seek(0)
                delim: str = self.csv_reader._detect_csv_delimiter(sample)
                reader = csv.DictReader(f_c, delimiter=delim)
                if reader.fieldnames:
                    raw_rows = list(reader)
        out: List[Tuple[List[str], str, Dict[str, str]]] = []
        for row in raw_rows:
            coords: List[str] = []
            emails: List[str] = []
            for col, val in row.items():
                if not col or not (val or "").strip():
                    continue
                is_ph, is_em = self.csv_reader._is_contact_column(col)
                if not (is_ph or is_em):
                    continue
                for sub in str(val).split(":::"):
                    norm_v: str = self.csv_reader._normalize_value(sub, is_ph, is_em)
                    if norm_v:
                        coords.append(norm_v)
                        if is_em:
                            emails.append(norm_v)
            identity: str = self.csv_reader._extract_full_name(row, emails)
            if identity:
                out.append((coords, identity, self._extract_row_extras(row)))
        return out
    def _collect_merged_records(self) -> List[Dict[str, object]]:
        """Lit CSV/vCard, applique exclusions et overrides, et fusionne par identité."""
        split_by_coord, merge_by_key = self._build_override_lookups()
        records_by_key: Dict[str, Dict[str, object]] = {}
        ordered_keys: List[str] = []

        for file_path in self.config.get_csv_files():
            for coords, clean_full_name, extras in self._iter_source_rows_with_pairs(file_path):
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
                        first_n, last_n, org_n = self._split_clean_identity(display_name)
                        records_by_key[norm_key] = {
                            "display_name": display_name,
                            "first_name": first_n,
                            "last_name": last_n,
                            "org_name": org_n,
                            "title": "",
                            "birthday": "",
                            "address": "",
                            "notes": "",
                            "website": "",
                            "emails": [],
                            "seen_emails": set(),
                            "phones": [],
                            "seen_phones": set(),
                        }
                        ordered_keys.append(norm_key)
                    rec = records_by_key[norm_key]
                    self._append_coord_to_record(rec, raw_coord)
                    self._merge_extras_into_record(rec, extras)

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
                e1, e2 = next(iter(emails), ""), (emails[1] if len(emails) > 1 else "")
                p1, p2 = next(iter(phones), ""), (phones[1] if len(phones) > 1 else "")
                addr: str = str(rec.get("address") or "")
                web: str = str(rec.get("website") or "")
                writer.writerow([
                    str(rec["display_name"]), str(rec["first_name"]), str(rec["last_name"]),
                    "Home" if e1 else "", e1, "Other" if e2 else "", e2,
                    "Mobile" if p1 else "", p1, "Other" if p2 else "", p2,
                    str(rec.get("org_name") or ""), str(rec.get("title") or ""),
                    str(rec.get("birthday") or ""), "Home" if addr else "", addr,
                    str(rec.get("notes") or ""), "Home" if web else "", web,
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
                    str(rec.get("org_name") or ""), str(rec.get("title") or ""),
                    str(rec.get("birthday") or ""), str(rec.get("address") or ""),
                    str(rec.get("notes") or ""), str(rec.get("website") or ""),
                ])
        return len(records)

    def export_vcard(self, records: List[Dict[str, object]], target_path: str) -> int:
        """Écrit le carnet corrigé au format vCard 3.0 UTF-8 (.vcf)."""
        lines: List[str] = []
        for rec in records:
            fn_val: str = self._escape_vcard_text(str(rec["display_name"]))
            last_val: str = self._escape_vcard_text(str(rec["last_name"]))
            first_val: str = self._escape_vcard_text(str(rec["first_name"]))
            lines.extend(["BEGIN:VCARD", "VERSION:3.0", f"N:{last_val};{first_val};;;", f"FN:{fn_val}"])
            if (org_v := self._escape_vcard_text(str(rec.get("org_name") or ""))):
                lines.append(f"ORG:{org_v}")
            if (title_v := self._escape_vcard_text(str(rec.get("title") or ""))):
                lines.append(f"TITLE:{title_v}")
            if (bday_v := str(rec.get("birthday") or "").strip()):
                lines.append(f"BDAY:{bday_v}")
            if (adr_v := self._escape_vcard_text(str(rec.get("address") or ""))):
                lines.append(f"ADR;TYPE=HOME:;;{adr_v};;;;")
            if (note_v := self._escape_vcard_text(str(rec.get("notes") or ""))):
                lines.append(f"NOTE:{note_v}")
            if (url_v := str(rec.get("website") or "").strip()):
                lines.append(f"URL:{url_v}")
            for idx, phone in enumerate(rec["phones"]):  # type: ignore[attr-defined]
                lines.append(f"TEL;TYPE={'CELL' if idx == 0 else 'VOICE'}:{phone}")
            for mail in rec["emails"]:  # type: ignore[attr-defined]
                lines.append(f"EMAIL;TYPE=INTERNET:{mail}")
            lines.append("END:VCARD")
        SharedCoreUtils.atomic_write_text(target_path, "\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        return len(records)

    def _build_source_extras_index(self) -> Dict[str, Dict[str, str]]:
        """Indexe les métadonnées riches des carnets sources par coordonnée et nom."""
        by_key: Dict[str, Dict[str, str]] = {}
        for file_path in self.config.get_csv_files():
            for coords, identity, extras in self._iter_source_rows_with_pairs(file_path):
                norm_id: str = ContactTextUtils.normalize_text(identity)
                if norm_id:
                    by_key.setdefault(norm_id, {}).update({k: v for k, v in extras.items() if v})
                for c in coords:
                    nk: str = self._normalize_coord_key(c)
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
            if dec not in allowed:
                continue
            disp: str = str(item.get("display_name") or "").strip()
            if not disp:
                continue
            first_n, last_n, org_n = self._split_clean_identity(disp)
            rec: Dict[str, object] = {
                "display_name": disp, "first_name": first_n, "last_name": last_n,
                "org_name": org_n, "title": "", "birthday": "", "address": "",
                "notes": "", "website": "", "emails": [], "seen_emails": set(),
                "phones": [], "seen_phones": set(),
            }
            norm_disp: str = ContactTextUtils.normalize_text(disp)
            if norm_disp in extras_index:
                self._merge_extras_into_record(rec, extras_index[norm_disp])
            for raw_id in item.get("identifiers", []):
                id_s: str = str(raw_id)
                self._append_coord_to_record(rec, id_s)
                nk: str = self._normalize_coord_key(id_s)
                if nk in extras_index:
                    self._merge_extras_into_record(rec, extras_index[nk])
            records.append(rec)
        return records

    def export_records(
        self, records: List[Dict[str, object]], target_path: str, fmt: str = "google_csv",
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
