# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module clean_formats_writer.py."""

import csv
import io
from typing import Any, Dict, List
from contact_normalizer.core_utils import SharedCoreUtils


class CleanContactsFormatsWriter:
    """
    Écrit les fiches de contacts nettoyées aux formats Google Contacts CSV,
    Outlook CSV et vCard 3.0 (.vcf) de manière atomique.
    """

    @staticmethod
    def escape_vcard_value(value: str) -> str:
        """Échappe les caractères spéciaux selon la norme RFC 6350 (vCard 3.0)."""
        return (
            value.replace("\\", "\\\\")
            .replace("\r\n", "\\n")
            .replace("\n", "\\n")
            .replace(";", "\\;")
            .replace(",", "\\,")
        )

    @staticmethod
    def write_google_csv(records: List[Dict[str, Any]], target_csv: str) -> None:
        """Écrit les fiches au format CSV compatible Google Contacts."""
        max_emails: int = max((len(r["emails"]) for r in records), default=1)
        max_phones: int = max((len(r["phones"]) for r in records), default=1)
        max_emails, max_phones = max(max_emails, 1), max(max_phones, 1)

        headers: List[str] = [
            "Given Name",
            "Family Name",
            "Name",
            "File As",
            "Birthday",
            "Address 1 - Formatted",
            "Notes",
            "Organization 1 - Name",
            "Organization 1 - Title",
            "Website 1 - Value",
        ]
        for i in range(1, max_emails + 1):
            headers.extend([f"E-mail {i} - Type", f"E-mail {i} - Value"])
        for j in range(1, max_phones + 1):
            headers.extend([f"Phone {j} - Type", f"Phone {j} - Value"])

        buf: io.StringIO = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(headers)

        for rec in records:
            row: List[str] = [
                rec.get("first_name", ""),
                rec.get("last_name", ""),
                rec.get("full_name", ""),
                rec.get("alias", ""),
                rec.get("birthday", ""),
                rec.get("address", ""),
                rec.get("notes", ""),
                rec.get("org_name", ""),
                rec.get("title", ""),
                rec.get("website", ""),
            ]
            for i in range(max_emails):
                if i < len(rec["emails"]):
                    row.extend(["Home" if i == 0 else "Other", rec["emails"][i]])
                else:
                    row.extend(["", ""])
            for j in range(max_phones):
                if j < len(rec["phones"]):
                    row.extend(["Mobile" if j == 0 else "Other", rec["phones"][j]])
                else:
                    row.extend(["", ""])
            writer.writerow(row)

        SharedCoreUtils.atomic_write_text(
            target_csv, buf.getvalue(), encoding="utf-8-sig"
        )

    @staticmethod
    def write_outlook_csv(records: List[Dict[str, Any]], target_csv: str) -> None:
        """Écrit les fiches au format CSV Outlook FR (séparateur ';')."""
        headers: List[str] = [
            "Nom complet",
            "Prénom",
            "Nom",
            "Adresse de messagerie",
            "Adresse de messagerie 2",
            "Téléphone mobile",
            "Téléphone professionnel",
            "Date de naissance",
            "Adresse personnelle",
            "Société",
            "Fonction",
            "Page Web",
            "Notes",
        ]
        buf: io.StringIO = io.StringIO()
        writer = csv.writer(buf, delimiter=";", lineterminator="\n")
        writer.writerow(headers)
        for rec in records:
            em: List[str] = rec.get("emails", [])
            ph: List[str] = rec.get("phones", [])
            writer.writerow(
                [
                    rec.get("full_name", ""),
                    rec.get("first_name", ""),
                    rec.get("last_name", ""),
                    em[0] if len(em) > 0 else "",
                    em[1] if len(em) > 1 else "",
                    ph[0] if len(ph) > 0 else "",
                    ph[1] if len(ph) > 1 else "",
                    rec.get("birthday", ""),
                    rec.get("address", ""),
                    rec.get("org_name", ""),
                    rec.get("title", ""),
                    rec.get("website", ""),
                    rec.get("notes", ""),
                ]
            )
        SharedCoreUtils.atomic_write_text(
            target_csv, buf.getvalue(), encoding="utf-8-sig"
        )

    @classmethod
    def write_vcard_30(cls, records: List[Dict[str, Any]], target_vcf: str) -> None:
        """Écrit les fiches au format vCard 3.0 (.vcf)."""
        lines: List[str] = []
        for rec in records:
            fn_esc: str = cls.escape_vcard_value(rec.get("full_name", ""))
            first_esc: str = cls.escape_vcard_value(rec.get("first_name", ""))
            last_esc: str = cls.escape_vcard_value(rec.get("last_name", ""))
            alias_esc: str = cls.escape_vcard_value(rec.get("alias", ""))

            lines.extend(
                [
                    "BEGIN:VCARD",
                    "VERSION:3.0",
                    f"N:{last_esc};{first_esc};;;",
                    f"FN:{fn_esc}",
                ]
            )
            if alias_esc and alias_esc != fn_esc:
                lines.append(f"NICKNAME:{alias_esc}")
            if rec.get("org_name"):
                lines.append(f"ORG:{cls.escape_vcard_value(rec['org_name'])}")
            if rec.get("title"):
                lines.append(f"TITLE:{cls.escape_vcard_value(rec['title'])}")
            if rec.get("birthday"):
                lines.append(f"BDAY:{cls.escape_vcard_value(rec['birthday'])}")
            if rec.get("address"):
                lines.append(
                    f"ADR;TYPE=HOME:;;{cls.escape_vcard_value(rec['address'])};;;;"
                )
            if rec.get("website"):
                lines.append(f"URL:{cls.escape_vcard_value(rec['website'])}")
            if rec.get("notes"):
                lines.append(f"NOTE:{cls.escape_vcard_value(rec['notes'])}")
            for idx_e, email in enumerate(rec.get("emails", [])):
                type_e: str = "PREF,INTERNET" if idx_e == 0 else "INTERNET"
                lines.append(f"EMAIL;TYPE={type_e}:{cls.escape_vcard_value(email)}")
            for idx_p, phone in enumerate(rec.get("phones", [])):
                type_p: str = "CELL" if idx_p == 0 else "VOICE"
                lines.append(f"TEL;TYPE={type_p}:{cls.escape_vcard_value(phone)}")
            lines.append("END:VCARD")

        content: str = "\r\n".join(lines) + ("\r\n" if lines else "")
        SharedCoreUtils.atomic_write_text(target_vcf, content, encoding="utf-8")
