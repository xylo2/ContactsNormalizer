# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Tests unitaires et d'intégration du pipeline ContactsNormalizer."""

import os
import sys
import tempfile
import unittest

ROOT_DIR: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.surname_exporter import ContactSurnameExporter
from contact_normalizer.text_utils import ContactTextUtils
from run_contacts import main as run_contacts_main


class TestContactsPipeline(unittest.TestCase):
    """
    Valide le socle commun, les règles de détection d'entités,
    la résolution d'homonymes, les particules et le pipeline complet.
    """

    def test_shared_normalization_and_duration(self) -> None:
        """Vérifie la normalisation des téléphones FR, alias e-mails et durées."""
        self.assertEqual(
            SharedCoreUtils.normalize_identifier("+33 6 12 34 56 78"), "0612345678"
        )
        self.assertEqual(
            SharedCoreUtils.normalize_identifier("0033612345678"), "0612345678"
        )
        self.assertEqual(
            SharedCoreUtils.normalize_email_alias("Jean.Dupont+impots@Gmail.com"),
            "jean.dupont@gmail.com",
        )
        self.assertEqual(SharedCoreUtils.format_duration(42.34), "42.3s")
        self.assertEqual(SharedCoreUtils.format_duration(169.1), "2 min 49s")
        self.assertEqual(SharedCoreUtils.format_duration(3912.0), "1 h 05 min 12s")

    def test_entity_and_location_rules(self) -> None:
        """Vérifie la distinction personne/société et l'abréviation des lieux."""
        first_names = {"jean", "marie", "sophie"}
        prefixes = {"cabinet", "mairie"}
        keywords = {"communication", "immobilier"}
        self.assertTrue(
            ContactTextUtils.is_non_person_entity(
                "Cabinet AnonVault", "0102030405", prefixes, keywords, first_names
            )
        )
        self.assertTrue(
            ContactTextUtils.is_non_person_entity(
                "Société Générale", "contact@sg.fr", prefixes, keywords, first_names
            )
        )
        self.assertFalse(
            ContactTextUtils.is_non_person_entity(
                "Jean Dupont", "0601020304", prefixes, keywords, first_names
            )
        )
        self.assertEqual(
            ContactTextUtils.abbreviate_locations_in_text("Agence Caen-Sud", {"caen"}),
            "Agence C.-Sud",
        )

    def test_surname_exporter_compound_and_unknown_first_names(self) -> None:
        """Vérifie l'export des noms pour prénoms composés et l'exclusion des inconnus."""
        with tempfile.TemporaryDirectory(prefix="test_surnames_") as tmp_dir:
            cfg = ContactsConfig(os.path.join(tmp_dir, "config.ini"))
            exporter = ContactSurnameExporter(cfg, {"jean", "luc", "anne"})
            count: int = exporter.export(
                {
                    "Jean-Luc Picard": "Picard",
                    "Zéphyrin Inconnu": "Inconnu",
                    "Anne Jean": "Jean",
                }
            )
            self.assertEqual(count, 1)
            with open(cfg.surnames_output_file, "r", encoding="utf-8") as f_sur:
                txt: str = f_sur.read()
            self.assertIn("Picard = P.", txt)
            self.assertNotIn("Inconnu", txt)
            self.assertNotIn("Jean = J.", txt)

    def test_full_contacts_pipeline_homonyms_particles_and_dedup(self) -> None:
        """Exécute le pipeline complet avec homonymes, particules et dédoublonnage."""
        with tempfile.TemporaryDirectory(prefix="test_contacts_") as tmp_dir:
            export_dir: str = os.path.join(tmp_dir, "export_contacts")
            os.makedirs(export_dir, exist_ok=True)
            with open(
                os.path.join(tmp_dir, "prenoms.txt"), "w", encoding="utf-8"
            ) as f_fn:
                f_fn.write("jean\njeanne\nmarie\n")
            with open(
                os.path.join(tmp_dir, "collisions_noms.txt"), "w", encoding="utf-8"
            ) as f_col:
                f_col.write("grand\nblanc\n")
            with open(
                os.path.join(export_dir, "contacts_test.csv"),
                "w",
                encoding="utf-8-sig",
                newline="",
            ) as f_csv:
                f_csv.write(
                    "First Name,Last Name,E-mail 1 - Value,Phone 1 - Value\n"
                    "Jean,Dupont,jean.dupont@exemple.fr,06 01 02 03 04\n"
                    "Jean,Dupont,,+33 6 01 02 03 04\n"
                    "Jean,Durand,jean.durand@exemple.fr,06 05 06 07 08\n"
                    "Jean,Dumont,jean.dumont@exemple.fr,06 09 10 11 12\n"
                    "Jean,Grand,jean.grand@exemple.fr,\n"
                    "Jean,,jeanne.martin@exemple.fr,\n"
                    "Jean,de La Fontaine,jean.lafontaine@exemple.fr,\n"
                    "Cabinet Alpha Bordeaux,,contact@alpha-conseil.fr,\n"
                    "Gaspard,Moreau,gaspard.moreau@exemple.fr,\n"
                )
            cfg_path: str = os.path.join(tmp_dir, "config.ini")
            with open(cfg_path, "w", encoding="utf-8") as f_cfg:
                f_cfg.write(
                    "[files]\ncsv_directory = export_contacts\ncsv_prefixes = contacts\n"
                    "first_names_file = prenoms.txt\nsuggested_first_names_file = prenoms_suggeres.txt\n"
                    "surname_collisions_file = collisions_noms.txt\nsurnames_output_file = noms_famille_contacts.txt\n"
                    "output_file = contacts_indexes.txt\nanonymized_output_file = contacts_anonymises.txt\n"
                    "deduplicated_output_file = contacts_dedoublonnes.txt\ninverted_output_file = contacts.txt\n"
                    "[formatting]\nclean_phone_spaces = true\n"
                    "[anonymizer]\nignored_domains = gmail, exemple\nentity_prefixes = cabinet\n"
                )
            self.assertEqual(run_contacts_main(["--config", cfg_path]), 0)
            config: ContactsConfig = ContactsConfig(config_path=cfg_path)
            with open(config.inverted_output_file, "r", encoding="utf-8") as f_out:
                content: str = f_out.read()
            self.assertEqual(content.count("0601020304=Jean D."), 1)
            self.assertIn("jean.durand@exemple.fr=Jean Du.", content)
            self.assertIn("jean.dumont@exemple.fr=Jean Du-2", content)
            self.assertIn("jeanne.martin@exemple.fr=Jean M.", content)
            self.assertIn("jean.lafontaine@exemple.fr=Jean de L.F.", content)
            self.assertIn("Cabinet Alpha B. (Alpha Conseil)", content)
            with open(config.surnames_output_file, "r", encoding="utf-8") as f_sur:
                sur_content: str = f_sur.read()
            self.assertIn("Dupont = D.", sur_content)
            self.assertNotIn("Grand = G.", sur_content)
            self.assertNotIn("Moreau = M.", sur_content)


if __name__ == "__main__":
    unittest.main()
