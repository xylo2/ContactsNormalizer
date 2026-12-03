# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module clean_records_builder.py."""

import csv
import os
import re
from typing import Any, Dict, List, Set, Tuple
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.csv_reader import GoogleContactsReader
from contact_normalizer.text_utils import ContactTextUtils
from contact_normalizer.vcard_reader import VCardContactsReader


class CleanRecordsBuilder:
    """
    Lit les carnets CSV et vCard, applique les surcharges manuelles (merges/splits),
    extrait les métadonnées riches et construit les fiches normalisées dédoublonnées.
    """

    EXTRA_FIELDS: Tuple[str, ...] = (
        "org_name", "title", "birthday", "address", "notes", "website"
    )

    def __init__(
        self,
        config: ContactsConfig,
        csv_reader: GoogleContactsReader,
        vcf_reader: VCardContactsReader,
    ) -> None:
        """Initialise le constructeur de fiches avec les lecteurs CSV et vCard."""
        self.config: ContactsConfig = config
        self.csv_reader: GoogleContactsReader = csv_reader
        self.vcf_reader: VCardContactsReader = vcf_reader

    @staticmethod
    def normalize_coord_key(raw_coord: str) -> str:
        """Canonise un e-mail ou un téléphone pour comparaison avec overrides."""
        clean: str = raw_coord.lstrip("* ").strip()
        if not clean:
            return ""
        if "@" in clean:
            return SharedCoreUtils.normalize_email_alias(clean, lowercase=True)
        return SharedCoreUtils.normalize_phone_identifier(clean) or clean

    def split_clean_identity(self, clean_full_name: str) -> Tuple[str, str, str]:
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
        org_name, person_part = ("", cleaned)
        if org_match:
            person_part = org_match.group(1).strip()
            org_name = org_match.group(2).strip()
        if " " in person_part:
            first_part, last_part = person_part.rsplit(" ", 1)
            return first_part.strip(), last_part.strip(), org_name
        return person_part, "", org_name
    @staticmethod
    def extract_row_extras(row: Dict[str, str]) -> Dict[str, str]:
        """Extrait anniversaire, adresse postale, notes, société, fonction et site web."""
        get_f = GoogleContactsReader._get_first_non_empty_field
        addr: str = get_f(row, ("Address 1 - Formatted", "Adresse postale", "Address", "Adresse"))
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
    def merge_extras_into_record(cls, rec: Dict[str, object], extras: Dict[str, str]) -> None:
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

    @classmethod
    def append_coord_to_record(cls, rec: Dict[str, object], raw_coord: str) -> None:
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

    def new_empty_record(self, display_name: str) -> Dict[str, object]:
        """Crée une structure de fiche contact vierge à partir d'un nom affiché."""
        first_n, last_n, org_n = self.split_clean_identity(display_name)
        return {
            "display_name": display_name, "first_name": first_n,
            "last_name": last_n, "org_name": org_n, "title": "",
            "birthday": "", "address": "", "notes": "", "website": "",
            "emails": [], "seen_emails": set(),
            "phones": [], "seen_phones": set(),
        }
    def build_override_lookups(self) -> Tuple[Dict[str, str], Dict[str, str]]:
        """Construit les tables (coord_norm -> nom_split, coord_ou_nom -> nom_merge)."""
        overrides: Dict[str, Any] = self.config.load_overrides()
        split_by_coord: Dict[str, str] = {}
        for raw_k, sp_info in overrides.get("splits", {}).items():
            if not isinstance(sp_info, dict):
                continue
            disp: str = str(sp_info.get("display_name") or "").strip()
            nk: str = self.normalize_coord_key(str(sp_info.get("identifier") or raw_k).strip())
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
                nk = self.normalize_coord_key(str(raw_id))
                if nk:
                    merge_by_key[nk] = disp
                merge_by_key[ContactTextUtils.normalize_text(str(raw_id))] = disp
        return split_by_coord, merge_by_key

    def _read_raw_source_rows(self, file_path: str) -> List[Dict[str, str]]:
        """Lit les dictionnaires bruts d'un fichier CSV ou vCard."""
        if not os.path.exists(file_path):
            return []
        if file_path.lower().endswith(".vcf"):
            return self.vcf_reader.parse_file_rows(file_path)
        with open(file_path, mode="r", encoding=self.config.encoding, newline="") as f_c:
            sample: str = f_c.read(4096)
            f_c.seek(0)
            reader = csv.DictReader(f_c, delimiter=self.csv_reader._detect_csv_delimiter(sample))
            return list(reader) if reader.fieldnames else []

    def iter_source_rows_with_pairs(
        self, file_path: str
    ) -> List[Tuple[List[str], str, Dict[str, str]]]:
        """Lit un fichier CSV ou vCard et retourne (coordonnées, identité, extras)."""
        out: List[Tuple[List[str], str, Dict[str, str]]] = []
        for row in self._read_raw_source_rows(file_path):
            coords, emails = [], []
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
                out.append((coords, identity, self.extract_row_extras(row)))
        return out
