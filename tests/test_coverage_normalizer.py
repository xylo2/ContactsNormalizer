# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests complémentaires et couverture des services de fusion et découverte."""

import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT_DIR: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR: str = os.path.join(ROOT_DIR, "src")
for _p in (ROOT_DIR, SRC_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from contact_normalizer.anonymizer import ContactsAnonymizer
from contact_normalizer.catalog_parser import (
    build_person_initial_alias,
    is_phone_or_email_col,
    parse_catalog_file_to_mapping,
)
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.contact_grouping_service import ContactGroupingService
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.csv_reader import GoogleContactsReader
from contact_normalizer.discovered_contacts_builder import (
    DiscoveredEmailContactsBuilder,
)
from contact_normalizer.inverter import ContactsInverter
from contact_normalizer.text_utils import ContactTextUtils
from contact_normalizer.vcard_reader import VCardContactsReader


class TestCoverageNormalizer(unittest.TestCase):
    """Couvre vCard, couples, domaines, inverter, grouping, parser et discovery."""

    def setUp(self) -> None:
        self.tmp_dir: str = tempfile.mkdtemp(prefix="test_cov_norm_")
        with open(
            os.path.join(self.tmp_dir, "prenoms.txt"), "w", encoding="utf-8"
        ) as f:
            f.write("camille\nmarc\nsophie\njean\nmarie\n")
        with open(os.path.join(self.tmp_dir, "villes.txt"), "w", encoding="utf-8") as f:
            f.write("lyon\nparis\n")
        self.ini_path: str = os.path.join(self.tmp_dir, "config.ini")
        with open(self.ini_path, "w", encoding="utf-8") as f_ini:
            f_ini.write(
                "[files]\n"
                "csv_directory = input_contacts\n"
                "first_names_file = prenoms.txt\n"
                "locations_file = villes.txt\n"
                "output_file = out/indexed.txt\n"
                "anonymized_output_file = out/anonymized.txt\n"
                "surnames_output_file = out/surnames.txt\n"
                "deduplicated_output_file = out/dedup.txt\n"
                "inverted_output_file = out/contacts.txt\n"
                "manual_contacts_file = out/manual.txt\n"
                "discovered_contacts_file = out/discovered.txt\n"
                "[domain_aliases]\n"
                "mon-cabinet = Cabinet Conseil\n"
            )
        self.cfg: ContactsConfig = ContactsConfig(self.ini_path)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_vcard_reader_and_anonymizer_couples_and_domains(self) -> None:
        """Couvre VCardContactsReader (.vcf) et ContactsAnonymizer."""
        os.makedirs(self.cfg.csv_directory, exist_ok=True)
        vcf_path: str = os.path.join(self.cfg.csv_directory, "contacts.vcf")
        with open(vcf_path, "w", encoding="utf-8") as f_vcf:
            f_vcf.write(
                "BEGIN:VCARD\nVERSION:3.0\n"
                "N:Dupont;Camille;Marie;;\n"
                "FN;ENCODING=QUOTED-PRINTABLE;CHARSET=UTF-8:Camille=20Dupont\n"
                "EMAIL:camille@mon-cabinet.fr\n"
                "TEL:+33 6 11 22\n 33 44\n"
                "END:VCARD\n"
                "BEGIN:VCARD\nVERSION:3.0\n"
                "ORG:Société Alpha;Lyon\n"
                "EMAIL:contact@alpha-conseil.co.uk\n"
                "END:VCARD\n"
            )
        pairs = VCardContactsReader(self.cfg).parse_file(vcf_path)
        self.assertEqual(len(pairs), 3)

        os.makedirs(os.path.dirname(self.cfg.output_file), exist_ok=True)
        with open(self.cfg.output_file, "w", encoding="utf-8") as f_idx:
            f_idx.write(
                "camille@mon-cabinet.fr=Camille-Marie Dupont\n"
                "couple@exemple.fr=Jean Dupont et Marie Martin\n"
                'rfc@exemple.fr="Service Client" <rfc@exemple.fr>\n'
                "contact@alpha-conseil.co.uk=Société Alpha (Lyon)\n"
                "0600000001=Marc Lefevre - Gmail\n"
                "0600000002=Marc Durand\n"
                "0600000003=Marc Dumont\n"
                "0600000004=Marc Dumond\n"
            )
        anon = ContactsAnonymizer(self.cfg)
        self.assertEqual(anon.process(), 8)
        with open(self.cfg.anonymized_output_file, "r", encoding="utf-8") as f_out:
            res: str = f_out.read()
        self.assertIn("Camille-Marie D. (Cabinet Conseil)", res)
        self.assertIn("Jean D. et Marie M.", res)
        self.assertIn("Service Client", res)
        self.assertIn("Société Alpha L.", res)
        self.assertIn("Marc Du-2", res)

    def test_inverter_and_csv_reader_special_cases(self) -> None:
        """Couvre ContactsInverter et les cas limites de GoogleContactsReader."""
        inv = ContactsInverter(self.cfg)
        with self.assertRaises(FileNotFoundError):
            inv.process()

        os.makedirs(os.path.dirname(self.cfg.deduplicated_output_file), exist_ok=True)
        with open(self.cfg.deduplicated_output_file, "w", encoding="utf-8") as f_ded:
            f_ded.write("0601020304=Zoé M.\n0605060708=Alain B.\n")
        self.assertEqual(inv.process(), 2)
        with open(self.cfg.inverted_output_file, "r", encoding="utf-8") as f_inv:
            lines = [ln.strip() for ln in f_inv if ln.strip()]
        self.assertEqual(lines, ["Alain B.=0605060708", "Zoé M.=0601020304"])
        reader = GoogleContactsReader(self.cfg)
        self.assertEqual(reader._strip_glued_trailing_initial("SophieD"), "Sophie")
        self.assertEqual(reader._sanitize_name_part('"Jean [perso]!!!"'), "Jean")
        self.assertEqual(
            reader._extract_identity_from_email(["nico.valmont@exemple.fr"]),
            ("Nicolas", "Valmont"),
        )
        self.assertEqual(
            reader._extract_identity_from_email(["valmontcamille@exemple.fr"]),
            ("Camille", "Valmont"),
        )
        self.assertEqual(
            ContactTextUtils.strip_provider_suffix("Jean Dupont (Yahoo)", {"yahoo"}),
            "Jean Dupont",
        )

    def test_grouping_catalog_parser_and_discovered_builder(self) -> None:
        """Couvre ContactGroupingService, catalog_parser et DiscoveredEmailContactsBuilder."""
        self.assertEqual(
            build_person_initial_alias("", "", fallback="Jean de La Fontaine"),
            "Jean de L. F.",
        )
        self.assertTrue(is_phone_or_email_col("E-mail 1 - Value"))
        self.assertFalse(is_phone_or_email_col("E-mail 1 - Type"))

        os.makedirs(self.cfg.csv_directory, exist_ok=True)
        csv_p: str = os.path.join(self.cfg.csv_directory, "sample.csv")
        with open(csv_p, "w", encoding="utf-8") as f_c:
            f_c.write(
                "First Name,Last Name,E-mail 1 - Value\nCamille,Dupont,cam@ex.fr\n"
            )
        mapping: dict = {}
        parse_catalog_file_to_mapping(csv_p, self.ini_path, mapping)
        self.assertIn("cam@ex.fr", mapping)

        c_dir: str = os.path.join(self.tmp_dir, "out")
        grp = ContactGroupingService(
            {"contacts_dir": c_dir, "contacts_file": self.cfg.inverted_output_file}
        )
        items = [
            {
                "display_name": "Jean Dupont",
                "alias": "Jean D.",
                "identifiers": ["0600000001"],
            },
            {"display_name": "J. Dupont", "alias": "J. D.", "identifiers": ["j@ex.fr"]},
        ]
        self.assertEqual(
            grp.merge_contact_items(items, "Jean Dupont", items), "Jean Dupont"
        )
        merged = grp.apply_overrides_to_items(items)
        self.assertEqual(len(merged), 1)
        self.assertEqual(grp.split_contact_item(merged[0], merged), 2)

        emails_pool: str = os.path.join(self.tmp_dir, "all_emails.txt")
        with open(emails_pool, "w", encoding="utf-8") as f_em:
            f_em.write(
                "sophie.martin@exemple.fr|Sophie Martin\nbot@https://www.google.com"
            )
        self.cfg.all_emails_file = emails_pool  # type: ignore[attr-defined]
        added, total = DiscoveredEmailContactsBuilder(self.cfg).build_or_update()
        self.assertEqual((added, total), (2, 2))

    def test_core_utils_and_tools_coverage(self) -> None:
        """Couvre SharedCoreUtils, check_code_rules et fix_docs_and_svg_urls."""
        self.assertEqual(
            SharedCoreUtils.resolve_config_path("config.ini", self.tmp_dir),
            os.path.normpath(self.ini_path),
        )
        self.assertEqual(SharedCoreUtils.normalize_fr_phone("invalid"), "")
        self.assertEqual(
            SharedCoreUtils.normalize_identifier("Test@Ex.FR"), "test@ex.fr"
        )
        self.assertEqual(SharedCoreUtils.format_duration(119.99), "2 min 0s")

        with (
            patch.object(os, "name", "posix"),
            patch("subprocess.Popen", side_effect=OSError("no systemd")),
        ):
            SharedCoreUtils.prevent_sleep(True)
            SharedCoreUtils.prevent_sleep(False)

        from tools import check_code_rules, fix_docs_and_svg_urls

        bad_py: str = os.path.join(self.tmp_dir, "bad.py")
        with open(bad_py, "w", encoding="utf-8") as f_b:
            f_b.write("x = 1\n")
        self.assertGreaterEqual(len(check_code_rules.check_file(bad_py)), 2)

        with patch("os.path.relpath", side_effect=ValueError("different drives")):
            cross_drive_errs = check_code_rules.check_file(bad_py)
        self.assertGreaterEqual(len(cross_drive_errs), 2)
        self.assertIn(os.path.abspath(bad_py), cross_drive_errs[0])

        svg_p: str = os.path.join(self.tmp_dir, "icon.svg")
        with open(svg_p, "w", encoding="utf-8") as f_s:
            f_s.write('<svg xmlns="http://' + 'w3.org"></svg>')
        self.assertEqual(
            fix_docs_and_svg_urls.fix_svg_namespace(self.tmp_dir), ["icon.svg"]
        )

        md_p: str = os.path.join(self.tmp_dir, "doc.md")
        with open(md_p, "w", encoding="utf-8") as f_m:
            f_m.write("https://github." + " com/test")
        self.assertEqual(
            fix_docs_and_svg_urls.fix_markdown_docs(self.tmp_dir), ["doc.md"]
        )

        tmp_f: str = os.path.join(self.tmp_dir, "iaexport")
        with open(tmp_f, "w", encoding="utf-8") as f_t:
            f_t.write("tmp")
        self.assertEqual(
            fix_docs_and_svg_urls.cleanup_temp_files(self.tmp_dir), ["iaexport"]
        )


if __name__ == "__main__":
    unittest.main()
