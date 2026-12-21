# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Lecteur et normaliseur d'exports vCard (.vcf, versions 2.1, 3.0 et 4.0)."""

import os
import quopri
import re
from typing import Dict, List, Optional, Tuple
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.csv_reader import GoogleContactsReader


class VCardContactsReader:
    """
    Lit et normalise les exports vCard (.vcf, versions 2.1, 3.0 et 4.0)
    afin d'en extraire des paires uniques (coordonnée, nom complet).
    """

    _SIMPLE_PROP_MAP: Dict[str, str] = {
        "FN": "Name",
        "TITLE": "Organization 1 - Title",
        "BDAY": "Birthday",
        "NOTE": "Notes",
        "URL": "Website 1 - Value",
    }

    def __init__(self, config: ContactsConfig) -> None:
        """Initialise le lecteur vCard avec la configuration active."""
        self.config: ContactsConfig = config
        self._csv_helper: GoogleContactsReader = GoogleContactsReader(config)

    def _read_vcf_text(self, vcf_path: str) -> str:
        """Lit un fichier .vcf en testant UTF-8 puis CP1252/Latin-1."""
        with open(vcf_path, mode="rb") as f_bin:
            raw_bytes: bytes = f_bin.read()
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                return raw_bytes.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw_bytes.decode("utf-8", errors="replace")

    @staticmethod
    def _unfold_lines(raw_text: str) -> List[str]:
        """Déplie les lignes continuées RFC 6350 et Quoted-Printable."""
        normalized: str = raw_text.replace("\r\n", "\n").replace("\r", "\n")
        unfolded: List[str] = list()
        for line in normalized.split("\n"):
            if not unfolded:
                unfolded.append(line)
                continue
            prev: str = unfolded[-1]
            if (
                "QUOTED-PRINTABLE" in prev.upper()
                and prev.endswith("=")
                and not prev.endswith("==")
            ):
                unfolded[-1] = prev[:-1] + line
            elif line.startswith((" ", "\t")):
                unfolded[-1] = prev + line[1:]
            else:
                unfolded.append(line)
        return unfolded

    @staticmethod
    def _unescape_vcard_text(text: str) -> str:
        """Déséchappe les séquences vCard (\\n, \\,, \\;, \\\\)."""
        res: str = text.replace("\\n", " ").replace("\\N", " ")
        res = res.replace("\\,", ",").replace("\\;", ";").replace("\\:", ":")
        res = res.replace("\\\\", "\\")
        return re.sub(r"\s+", " ", res).strip()

    @classmethod
    def _decode_property_value(cls, params_upper: str, raw_val: str) -> str:
        """Décode une valeur vCard Quoted-Printable ou échappée."""
        value: str = raw_val
        if "QUOTED-PRINTABLE" in params_upper:
            charset: str = "utf-8"
            m_cs: Optional[re.Match[str]] = re.search(
                r"CHARSET=([A-Z0-9_\-]+)", params_upper
            )
            if m_cs:
                charset = m_cs.group(1).lower()
            try:
                decoded_bytes: bytes = quopri.decodestring(
                    value.encode("latin-1", errors="ignore")
                )
                value = decoded_bytes.decode(charset, errors="replace")
            except Exception:
                pass
        return cls._unescape_vcard_text(value)

    @classmethod
    def _split_structured_name(cls, raw_n: str) -> Tuple[str, str, str]:
        """Décompose le champ structuré N (Nom;Prénom;SecondPrénom;...)."""
        escaped_placeholder: str = "\x00SEMI\x00"
        safe_n: str = raw_n.replace("\\;", escaped_placeholder)
        parts: List[str] = [
            cls._unescape_vcard_text(p.replace(escaped_placeholder, ";"))
            for p in safe_n.split(";")
        ]
        last_name: str = parts[0] if len(parts) > 0 else ""
        first_name: str = parts[1] if len(parts) > 1 else ""
        middle_name: str = parts[2] if len(parts) > 2 else ""
        return first_name, middle_name, last_name

    @classmethod
    def _format_adr_value(cls, params_upper: str, raw_val: str) -> str:
        """Formate un champ ADR vCard en adresse lisible sur une ligne."""
        decoded: str = cls._decode_property_value(params_upper, raw_val)
        parts: List[str] = [p.strip() for p in decoded.split(";") if p.strip()]
        return ", ".join(parts)

    def _apply_vcard_property(
        self,
        fields: Dict[str, str],
        emails: List[str],
        phones: List[str],
        prop_name: str,
        params_upper: str,
        raw_val: str,
    ) -> None:
        """Applique une propriété vCard décodée au dictionnaire cible."""
        if prop_name == "N":
            fn, mn, ln = self._split_structured_name(
                self._decode_property_value(params_upper, raw_val)
            )
            fields["First Name"] = fields["First Name"] or fn
            fields["Middle Name"] = fields["Middle Name"] or mn
            fields["Last Name"] = fields["Last Name"] or ln
        elif prop_name == "ORG":
            raw_org = self._decode_property_value(params_upper, raw_val)
            org_parts: List[str] = [p.strip() for p in raw_org.split(";") if p.strip()]
            fields["Organization Name"] = fields["Organization Name"] or " ".join(
                org_parts
            )
        elif prop_name == "ADR":
            fields["Address 1 - Formatted"] = fields[
                "Address 1 - Formatted"
            ] or self._format_adr_value(params_upper, raw_val)
        elif prop_name in self._SIMPLE_PROP_MAP:
            col = self._SIMPLE_PROP_MAP[prop_name]
            fields[col] = fields[col] or self._decode_property_value(
                params_upper, raw_val
            )
        elif prop_name == "EMAIL":
            if mail_val := self._decode_property_value(params_upper, raw_val):
                emails.append(mail_val)
        elif prop_name == "TEL":
            if tel_val := self._decode_property_value(params_upper, raw_val):
                phones.append(tel_val)

    def _card_to_synthetic_row(self, card_lines: List[str]) -> Dict[str, str]:
        """Convertit les propriétés d'un bloc VCARD en dictionnaire riche."""
        fields: Dict[str, str] = {
            "First Name": "",
            "Middle Name": "",
            "Last Name": "",
            "Name": "",
            "Organization Name": "",
            "Organization 1 - Title": "",
            "Birthday": "",
            "Address 1 - Formatted": "",
            "Notes": "",
            "Website 1 - Value": "",
        }
        emails: List[str] = list()
        phones: List[str] = list()
        for line in card_lines:
            if ":" not in line:
                continue
            prop_header, raw_val = line.split(":", 1)
            prop_parts: List[str] = prop_header.split(";")
            prop_name: str = prop_parts[0].strip().upper().rsplit(".", 1)[-1]
            self._apply_vcard_property(
                fields,
                emails,
                phones,
                prop_name,
                ";".join(prop_parts[1:]).upper(),
                raw_val,
            )
        fields["E-mail 1 - Value"] = " ::: ".join(emails)
        fields["Phone 1 - Value"] = " ::: ".join(phones)
        return fields

    def parse_file_rows(self, vcf_path: str) -> List[Dict[str, str]]:
        """Parse un fichier .vcf et retourne les lignes normalisées."""
        if not os.path.exists(vcf_path):
            return list()
        rows: List[Dict[str, str]] = list()
        in_card: bool = False
        current_card: List[str] = list()
        for raw_line in self._unfold_lines(self._read_vcf_text(vcf_path)):
            line: str = raw_line.strip()
            if not line:
                continue
            upper_line: str = line.upper()
            if upper_line == "BEGIN:VCARD":
                in_card, current_card = True, list()
            elif upper_line == "END:VCARD":
                if in_card and current_card:
                    rows.append(self._card_to_synthetic_row(current_card))
                in_card, current_card = False, list()
            elif in_card:
                current_card.append(line)
        return rows

    def parse_file(self, vcf_path: str) -> List[Tuple[str, str]]:
        """Parse un fichier .vcf et retourne les couples (coordonnée, nom)."""
        records: List[Tuple[str, str]] = list()
        for row in self.parse_file_rows(vcf_path):
            emails, phones = self._csv_helper.extract_coordinates(row)
            full_name: str = self._csv_helper.extract_full_name(row, emails)
            if not full_name or self.config.is_contact_excluded("", label=full_name):
                continue
            for coord in emails + phones:
                if not self.config.is_contact_excluded(coord, label=full_name):
                    records.append((coord, full_name))
        return records
