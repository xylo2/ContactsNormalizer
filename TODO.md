# Suivi des tâches — ContactsNormalizer

## Reste à faire

### Lot 5 — Élimination du code mort, cohérence & qualité
- [ ] Supprimer le code mort et les alias rétrocompatibles inutilisés :
  - Retirer `CleanContactsExporter._collect_merged_records()` (`src/contact_normalizer/clean_exporter.py`).
  - Retirer `SharedCoreUtils.normalize_fr_phone()` et `SharedCoreUtils.prevent_sleep()` (`src/contact_normalizer/core_utils.py`, tester `SystemSleepController` directement via `power_utils.py`).
  - Supprimer définitivement `ContactsInverter` (`src/contact_normalizer/inverter.py`) et harmoniser le contrat unique `Coordonnée = Alias` dans tout le dépôt (`discovered_contacts_builder.py`).
  - Retirer les wrappers pass-through superflus de `src/contact_normalizer/text_utils.py` (`normalize_email_alias`, `normalize_text`, `strip_provider_suffix`, `abbreviate_locations_in_text`).
  - Export ciblé : `export ContactsNormalizer -s src/contact_normalizer/clean_exporter.py src/contact_normalizer/core_utils.py src/contact_normalizer/power_utils.py src/contact_normalizer/inverter.py src/contact_normalizer/text_utils.py src/contact_normalizer/discovered_contacts_builder.py`
- [ ] Renforcer la validation des adresses e-mail découvertes (`DiscoveredEmailContactsBuilder.is_valid_discoverable_email` dans `src/contact_normalizer/discovered_contacts_builder.py`) :
  - Utiliser une expression régulière conforme aux spécifications officielles (RFC 5322 / HTML5) autorisant explicitement les sous-adresses `+` (ex. `blibli+toto@gmail.com`) tout en rejetant les URLs (`://`) et caractères invalides.
  - Export ciblé : `export ContactsNormalizer -s src/contact_normalizer/discovered_contacts_builder.py`
- [ ] Unifier le découpage `Prénom / Particule / Nom` et les colonnes CSV reconnues :
  - Centraliser les tuples de colonnes CSV et la logique de séparation `Prénom + particules + Nom` partagés entre `alias_formatter.py`, `catalog_parser.py`, `clean_records_builder.py`, `csv_reader.py`, `contact_metadata.py` et `first_name_suggester.py`.
  - Export ciblé : `export ContactsNormalizer -s src/contact_normalizer/alias_formatter.py src/contact_normalizer/catalog_parser.py src/contact_normalizer/clean_records_builder.py src/contact_normalizer/csv_reader.py`
- [ ] Éliminer le double parsing CSV/vCard entre `ContactsMetadataLoader` et `SourceRecordsIndex` lors de l'enchaînement pipeline + export propre.
  - Export ciblé : `export ContactsNormalizer -s src/contact_normalizer/contact_metadata.py src/contact_normalizer/source_records_index.py`
- [ ] Découpler les tests des méthodes internes et couvrir les cas limites manquants :
  - Nettoyer `tests/test_coverage_normalizer.py` (passer `all_emails_file` via `config.ini` et tester via l'API publique plutôt que les méthodes privées `_strip_glued_trailing_initial`, `_sanitize_name_part`, `_extract_identity_from_email`).
  - Ajouter des tests sur les homonymes à apostrophe (`D'Artagnan`), les fusions en cascade dans `ContactGroupingService` et l'exclusion de numéros internationaux.
  - Export ciblé : `export ContactsNormalizer -s tests/test_coverage_normalizer.py src/contact_normalizer/contact_grouping_service.py`

### Priorité basse & points à discuter
- [ ] **[Priorité basse]** Uniformiser la canonisation des numéros internationaux (`0032...` -> `+32...`) dans `SharedCoreUtils.normalize_phone_identifier` (`src/contact_normalizer/core_utils.py`) afin qu'elle s'applique aussi à l'exclusion (`excluded_contacts.txt`), aux fusions et à l'export propre.
- [ ] **[Priorité basse — À discuter]** Isolation de `csv_directory` dans `ContactsConfig._resolve_isolated_csv_dir()` (`src/contact_normalizer/config_manager.py`) : arbitrer le comportement lors de la duplication d'un dossier d'affaire (lien partagé vers un carnet commun vs copie isolée) et éviter d'écraser les commentaires `#` de `config.ini` lors de la lecture.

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
