# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Tests unitaires pour l'export nominatif nettoyé (CSV Google & vCard .vcf)."""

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
    """Vérifie la fusion, la correction et l'export CSV Google / vCard .vcf."""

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
    def test_merge_and_export_google_csv_and_vcard(self) -> None:
        """Vérifie la fusion multi-fiches, la correction de casse/inversion et l'export."""
        csv_file: str = os.path.join(self.in_dir, "google.csv")
        with open(csv_file, "w", encoding="utf-8-sig", newline="") as f_csv:
            f_csv.write(
                "First Name,Last Name,E-mail 1 - Value,Phone 1 - Value\n"
                "Dupont,Jean,jean.dupont+impots@exemple.fr,+33 6 01 02 03 04\n"
                "Jean,Dupont,jean.dupont@exemple.fr,06 01 02 03 04\n"
                "Cabinet Alpha,,contact@alpha.fr,01 02 03 04 05\n"
            )

        vcf_file: str = os.path.join(self.in_dir, "mobile.vcf")
        with open(vcf_file, "w", encoding="utf-8") as f_vcf:
            f_vcf.write(
                "BEGIN:VCARD\nVERSION:3.0\n"
                "N:Dupont;Jean;;;\n"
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

        org_row = by_name["Cabinet Alpha"]
        self.assertEqual(org_row["Organization 1 - Name"], "Cabinet Alpha")

        with open(cfg.clean_vcf_output_file, "r", encoding="utf-8") as f_v_out:
            vcf_txt: str = f_v_out.read()
        self.assertIn("FN:Jean Dupont", vcf_txt)
        self.assertIn("TEL;TYPE=CELL:0601020304", vcf_txt)
        self.assertIn("TEL;TYPE=VOICE:0788990011", vcf_txt)


if __name__ == "__main__":
    unittest.main()
