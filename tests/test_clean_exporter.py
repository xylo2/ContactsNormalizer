# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Tests unitaires pour l'export nominatif nettoyé (CSV Google, Outlook & vCard .vcf)."""

import csv
import os
import shutil
import sys
import tempfile
import unittest

ROOT_DIR: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR: str = os.path.join(ROOT_DIR, "src")
for _p in (ROOT_DIR, SRC_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from contact_normalizer.clean_exporter import CleanContactsExporter
from contact_normalizer.config_manager import ContactsConfig
from run_contacts import main as run_contacts_main


class TestCleanContactsExporter(unittest.TestCase):
    """Vérifie la fusion, la correction et l'export CSV Google / Outlook / vCard .vcf."""

    def setUp(self) -> None:
        self.tmp_dir: str = tempfile.mkdtemp(prefix="test_clean_exp_")
        self.in_dir: str = os.path.join(self.tmp_dir, "input_contacts")
        os.makedirs(self.in_dir, exist_ok=True)
        with open(os.path.join(self.tmp_dir, "prenoms.txt"), "w", encoding="utf-8") as f:
            f.write("jean\ncamille\nsophie\n")
        self.ini_path: str = os.path.join(self.tmp_dir, "config.ini")
        with open(self.ini_path, "w", encoding="utf-8") as f_ini:
            f_ini.write(
                "[files]\n"
                "csv_directory = input_contacts\n"
                "first_names_file = prenoms.txt\n"
                "clean_csv_output_file = out/google_contacts_clean.csv\n"
                "clean_vcf_output_file = out/contacts_clean.vcf\n"
            )

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp_dir, ignore_errors=True)
    def test_merge_and_export_google_csv_and_vcard_with_rich_metadata(self) -> None:
        """Vérifie la fusion, l'identité et la conservation BDAY, ADR, NOTE, ORG, TITLE, URL."""
        csv_file: str = os.path.join(self.in_dir, "google.csv")
        with open(csv_file, "w", encoding="utf-8-sig", newline="") as f_csv:
            f_csv.write(
                "First Name,Last Name,E-mail 1 - Value,Phone 1 - Value,Birthday,Address 1 - Formatted,Notes,Website 1 - Value\n"
                "Dupont,Jean,jean.dupont+impots@exemple.fr,+33 6 01 02 03 04,1985-07-14,\"12 rue des Lilas, 14000 Caen\",Dossier principal,https://exemple.fr\n"
                "Jean,Dupont,jean.dupont@exemple.fr,06 01 02 03 04,,,Note secondaire,\n"
                "Cabinet Alpha,,contact@alpha.fr,01 02 03 04 05,,,,\n"
            )

        vcf_file: str = os.path.join(self.in_dir, "mobile.vcf")
        with open(vcf_file, "w", encoding="utf-8") as f_vcf:
            f_vcf.write(
                "BEGIN:VCARD\nVERSION:3.0\n"
                "N:Dupont;Jean;;;\n"
                "TITLE:Architecte\n"
                "TEL:07 88 99 00 11\n"
                "EMAIL:jean.pro@entreprise.fr\n"
                "END:VCARD\n"
            )

        rc: int = run_contacts_main(["--config", self.ini_path, "--export-clean"])
        self.assertEqual(rc, 0)

        cfg = ContactsConfig(self.ini_path)
        self.assertTrue(os.path.isfile(cfg.clean_csv_output_file))
        self.assertTrue(os.path.isfile(cfg.clean_vcf_output_file))

        with open(cfg.clean_csv_output_file, "r", encoding="utf-8-sig") as f_out:
            rows = list(csv.DictReader(f_out))
        self.assertEqual(len(rows), 2)

        by_name = {r["Name"]: r for r in rows}
        jean_row = by_name["Jean Dupont"]
        self.assertEqual(jean_row["Given Name"], "Jean")
        self.assertEqual(jean_row["Family Name"], "Dupont")
        self.assertEqual(jean_row["E-mail 1 - Value"], "jean.dupont@exemple.fr")
        self.assertEqual(jean_row["E-mail 2 - Value"], "jean.pro@entreprise.fr")
        self.assertEqual(jean_row["Phone 1 - Value"], "0601020304")
        self.assertEqual(jean_row["Phone 2 - Value"], "0788990011")
        self.assertEqual(jean_row["Birthday"], "1985-07-14")
        self.assertEqual(jean_row["Address 1 - Formatted"], "12 rue des Lilas, 14000 Caen")
        self.assertIn("Dossier principal", jean_row["Notes"])
        self.assertIn("Note secondaire", jean_row["Notes"])
        self.assertEqual(jean_row["Organization 1 - Title"], "Architecte")
        self.assertEqual(jean_row["Website 1 - Value"], "https://exemple.fr")
        org_row = by_name["Cabinet Alpha"]
        self.assertEqual(org_row["Organization 1 - Name"], "Cabinet Alpha")

        with open(cfg.clean_vcf_output_file, "r", encoding="utf-8") as f_v_out:
            vcf_txt: str = f_v_out.read()
        self.assertIn("FN:Jean Dupont", vcf_txt)
        self.assertIn("BDAY:1985-07-14", vcf_txt)
        self.assertIn("TITLE:Architecte", vcf_txt)
        self.assertIn("ADR;TYPE=HOME:;;12 rue des Lilas\\, 14000 Caen;;;;", vcf_txt)
        self.assertIn("URL:https://exemple.fr", vcf_txt)
        self.assertIn("TEL;TYPE=CELL:0601020304", vcf_txt)
        self.assertIn("TEL;TYPE=VOICE:0788990011", vcf_txt)
    def test_overrides_outlook_csv_and_ui_items_rich_enrichment(self) -> None:
        """Vérifie overrides, export Outlook et enrichissement des fiches GUI depuis vCard."""
        import json

        cfg = ContactsConfig(self.ini_path)
        os.makedirs(os.path.dirname(cfg.overrides_file), exist_ok=True)
        with open(cfg.overrides_file, "w", encoding="utf-8") as f_ov:
            json.dump(
                {
                    "splits": {
                        "camille.a@gmail.com": {
                            "display_name": "Camille (gmail.com)",
                            "identifier": "camille.a@gmail.com",
                        }
                    },
                    "merges": {
                        "marc lefevre": {
                            "display_name": "Marc Lefevre",
                            "identifiers": ["marc.lefevre@exemple.fr", "0611223344"],
                        }
                    },
                },
                f_ov,
            )

        csv_file: str = os.path.join(self.in_dir, "homonyms.csv")
        with open(csv_file, "w", encoding="utf-8-sig", newline="") as f_csv:
            f_csv.write(
                "First Name,Last Name,E-mail 1 - Value,Phone 1 - Value\n"
                "Camille,,camille.a@gmail.com ::: camille.b@orange.fr,\n"
                "Marc,Lefevre,marc.lefevre@exemple.fr,\n"
                "M. Lefevre,,06 11 22 33 44,\n"
            )

        vcf_rich: str = os.path.join(self.in_dir, "garde.vcf")
        with open(vcf_rich, "w", encoding="utf-8") as f_vr:
            f_vr.write(
                "BEGIN:VCARD\nVERSION:3.0\n"
                "N:Un;Gardé;;;\n"
                "EMAIL:g1@ex.fr\n"
                "BDAY:1990-03-21\n"
                "ADR:;;5 avenue Foch;Paris;;75016;France\n"
                "NOTE:Contact prioritaire\n"
                "END:VCARD\n"
            )

        exporter = CleanContactsExporter(config=cfg)
        records = exporter._collect_merged_records()
        names = {str(r["display_name"]) for r in records}
        self.assertIn("Camille (gmail.com)", names)
        self.assertIn("Marc Lefevre", names)

        ui_items = [
            {"display_name": "Gardé Un", "identifiers": ["g1@ex.fr", "0600000001"], "decision": "keep"},
            {"display_name": "À Trier Deux", "identifiers": ["t2@ex.fr"], "decision": "undecided"},
            {"display_name": "Ignoré Trois", "identifiers": ["i3@ex.fr"], "decision": "ignore"},
        ]
        keep_recs = exporter.normalize_ui_items_to_records(ui_items, allowed_decisions={"keep"})
        self.assertEqual(len(keep_recs), 1)
        outlook_p: str = os.path.join(self.tmp_dir, "out", "outlook.csv")
        self.assertEqual(exporter.export_records(keep_recs, outlook_p, fmt="outlook_csv"), 1)
        with open(outlook_p, "r", encoding="utf-8-sig") as f_out:
            out_txt: str = f_out.read()
        self.assertIn("Nom complet;Prénom;Nom;", out_txt)
        self.assertIn("Gardé Un", out_txt)
        self.assertIn("1990-03-21", out_txt)
        self.assertIn("5 avenue Foch", out_txt)
        self.assertIn("Contact prioritaire", out_txt)
        self.assertNotIn("Ignoré Trois", out_txt)
