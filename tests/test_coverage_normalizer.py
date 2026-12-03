# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Tests complémentaires pour porter la couverture au-dessus de 85 %."""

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
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.csv_reader import GoogleContactsReader
from contact_normalizer.inverter import ContactsInverter
from contact_normalizer.text_utils import ContactTextUtils
from contact_normalizer.vcard_reader import VCardContactsReader


class TestCoverageNormalizer(unittest.TestCase):
    """Couvre vCard, couples, domaines, inverter, core_utils et tools."""

    def setUp(self) -> None:
        self.tmp_dir: str = tempfile.mkdtemp(prefix="test_cov_norm_")
        with open(os.path.join(self.tmp_dir, "prenoms.txt"), "w", encoding="utf-8") as f:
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
                "[domain_aliases]\n"
                "mon-cabinet = Cabinet Conseil\n"
            )
        self.cfg: ContactsConfig = ContactsConfig(self.ini_path)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp_dir, ignore_errors=True)
    def test_vcard_reader_and_anonymizer_couples_and_domains(self) -> None:
        """Couvre VCardContactsReader (.vcf) et ContactsAnonymizer (couples, domaines, RFC)."""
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
        vcf_reader = VCardContactsReader(self.cfg)
        pairs = vcf_reader.parse_file(vcf_path)
        self.assertEqual(len(pairs), 3)

        os.makedirs(os.path.dirname(self.cfg.output_file), exist_ok=True)
        with open(self.cfg.output_file, "w", encoding="utf-8") as f_idx:
            f_idx.write(
                "camille@mon-cabinet.fr=Camille-Marie Dupont\n"
                "couple@exemple.fr=Jean Dupont et Marie Martin\n"
                "rfc@exemple.fr=\"Service Client\" <rfc@exemple.fr>\n"
                "contact@alpha-conseil.co.uk=Société Alpha (Lyon)\n"
                "0600000001=Marc Lefevre - Gmail\n"
                "0600000002=Marc Durand\n"
                "0600000003=Marc Dumont\n"
                "0600000004=Marc Dumond\n"
            )
        anon = ContactsAnonymizer(self.cfg)
        count: int = anon.process()
        self.assertEqual(count, 8)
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
    def test_core_utils_and_tools_coverage(self) -> None:
        """Couvre SharedCoreUtils, check_code_rules, fix_docs et run_tests_clip."""
        self.assertEqual(
            SharedCoreUtils.resolve_config_path("config.ini", self.tmp_dir),
            os.path.normpath(self.ini_path),
        )
        self.assertEqual(SharedCoreUtils.normalize_fr_phone("invalid"), "")
        self.assertEqual(SharedCoreUtils.normalize_identifier("Test@Ex.FR"), "test@ex.fr")
        self.assertEqual(SharedCoreUtils.format_duration(119.99), "2 min 0s")

        with patch.object(os, "name", "posix"), patch(
            "subprocess.Popen", side_effect=OSError("no systemd")
        ):
            SharedCoreUtils.prevent_sleep(True)
            SharedCoreUtils.prevent_sleep(False)

        from tools import check_code_rules, fix_docs_and_svg_urls, run_tests_clip

        bad_py: str = os.path.join(self.tmp_dir, "bad.py")
        with open(bad_py, "w", encoding="utf-8") as f_b:
            f_b.write("x = 1\n")
        errs = check_code_rules.check_file(bad_py, check_docstrings=True)
        self.assertGreaterEqual(len(errs), 2)

        svg_p: str = os.path.join(self.tmp_dir, "icon.svg")
        with open(svg_p, "w", encoding="utf-8") as f_s:
            f_s.write('<svg xmlns="http://www.w3.org/2000/svg"></svg>')
        self.assertEqual(fix_docs_and_svg_urls.fix_svg_namespace(self.tmp_dir), ["icon.svg"])

        md_p: str = os.path.join(self.tmp_dir, "doc.md")
        broken: str = "https://github." + " com/test"
        with open(md_p, "w", encoding="utf-8") as f_m:
            f_m.write(broken)
        self.assertEqual(fix_docs_and_svg_urls.fix_markdown_docs(self.tmp_dir), ["doc.md"])

        tmp_f: str = os.path.join(self.tmp_dir, "iaexport")
        with open(tmp_f, "w", encoding="utf-8") as f_t:
            f_t.write("tmp")
        self.assertEqual(fix_docs_and_svg_urls.cleanup_temp_files(self.tmp_dir), ["iaexport"])

        sample_cov: str = (
            "=== COUVERTURE (10 tests) ===\n"
            "src/contact_normalizer/a.py | 100.0% | 10/10\n"
            "src/contact_normalizer/b.py | 88.0% | 22/25\n"
            "COUVERTURE GLOBALE | 94.0%\n"
            "TEMPS TESTS : 0.42s\n"
        )
        extracted: str = run_tests_clip.extract_coverage_section(sample_cov)
        self.assertIn("COUVERTURE GLOBALE | 94.0%", extracted)
        self.assertNotIn("100.0%", extracted)


if __name__ == "__main__":
    unittest.main()
