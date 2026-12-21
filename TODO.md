# Suivi des tâches — ContactsNormalizer

## Reste à faire

### Lot 5 — Élimination du code mort & allègement des modules proches des seuils
- [ ] Supprimer les alias rétrocompatibles inutilisés et le code mort :
  - Retirer `CleanContactsExporter._collect_merged_records()` (`src/contact_normalizer/clean_exporter.py`).
  - Retirer `SharedCoreUtils.normalize_fr_phone()` et `SharedCoreUtils.prevent_sleep()` (`src/contact_normalizer/core_utils.py`, tester `SystemSleepController` directement via `power_utils.py`).
  - Statuer sur la suppression définitive de `ContactsInverter` (`src/contact_normalizer/inverter.py`).
  - Export ciblé : `export ContactsNormalizer -s src/contact_normalizer/clean_exporter.py src/contact_normalizer/core_utils.py src/contact_normalizer/power_utils.py src/contact_normalizer/inverter.py`
- [ ] Alléger les fichiers et fonctions proches des plafonds de taille :
  - Découper `src/contact_normalizer/contact_grouping_service.py` (248/250 lignes) en extrayant la lecture/écriture de `contacts.txt`.
  - Alléger `src/contact_normalizer/clean_formats_writer.py::write_google_csv` (50/50 lignes) en extrayant la construction d'une ligne CSV.
  - Export ciblé : `export ContactsNormalizer -s src/contact_normalizer/contact_grouping_service.py src/contact_normalizer/clean_formats_writer.py`
- [ ] Éliminer le double parsing CSV/vCard entre `ContactsMetadataLoader` et `SourceRecordsIndex` lors de l'enchaînement pipeline + export propre.
  - Export ciblé : `export ContactsNormalizer -s src/contact_normalizer/contact_metadata.py src/contact_normalizer/source_records_index.py`
- [ ] Nettoyer `tests/test_coverage_normalizer.py` pour passer `all_emails_file` via `config.ini` plutôt que par mutation dynamique d'attribut.

## Terminé

### Lot 3 — Assainissement architectural & finitions
- [x] Corriger les 2 derniers tests en échec (`Camille (gmail.com)` / `M. Lefevre` et exclusion de `Moreau = M.`).
- [x] Ramener `clean_records_builder.py`, `clean_exporter.py` et `vcard_reader.py` sous les plafonds de taille.
- [x] Isoler `SystemSleepController` dans `src/contact_normalizer/power_utils.py`.

### Lot 4 — Consolidation architecturale
- [x] Ramener `anonymizer.py` (`alias_formatter.py`) et `config_manager.py` (`excluded_contacts_store.py`) sous 250 lignes.
- [x] Unifier la lecture CSV/vCard et rendre publiques `extract_coordinates`, `extract_full_name` et `iter_csv_rows` sur `GoogleContactsReader`.
- [x] Remplacer l'heuristique `"(" in data["alias"]` par un marquage explicite des alias issus d'un `split` manuel.
- [x] Découpler les tests des méthodes internes et renforcer la couverture métier (`test_clean_exporter.py` et `test_contacts_pipeline.py`).
- [x] Unifier les primitives de normalisation texte entre `core_utils.py` et `text_utils.py`.
