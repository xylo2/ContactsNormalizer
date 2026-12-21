# Contrats d'interface `ContactsNormalizer`

Document de référence pour garantir le respect exact des signatures, chemins et fichiers échangés.

## 1. Exécution CLI (`run_contacts.py`)
- Pipeline standard (extraction, anonymisation et dédoublonnage) :
  `python run_contacts.py --config <chemin_vers>/config.ini`
- Avec génération des carnets nominatifs nettoyés (CSV Google & vCard 3.0 `.vcf`) :
  `python run_contacts.py --config <chemin_vers>/config.ini --export-clean`

## 2. Clés `config.ini` reconnues (`ContactsConfig`)

### Section `[files]` (chemins résolus relativement au dossier de `config.ini`)
- `csv_directory` : dossier source contenant les exports `.csv` et `.vcf` (défaut : `input_contacts`).
- `csv_prefixes` : préfixes de noms de fichiers filtrés, séparés par des virgules (défaut : vide = tous).
- `encoding` : encodage de lecture des CSV (défaut : `utf-8-sig`).
- `first_names_file`, `locations_file`, `surname_collisions_file`, `excluded_words_file` : référentiels lexicaux.
- `excluded_contacts_file` : liste noire persistante des contacts supprimés par l'application appelante
  (défaut : `output_contacts/excluded_contacts.txt`).
- `overrides_file` : règles manuelles de fusion et défusion au format JSON
  (défaut : `output_contacts/contacts_overrides.json`).
- `all_emails_file` : pool optionnel des adresses e-mail brutes découvertes hors carnet (défaut : vide).
- `inverted_output_file` : fichier final trié `Coordonnée = Alias` (défaut : `output_contacts/contacts.txt`).
- `manual_contacts_file` : règles manuelles `Cible = Alias` (défaut : `output_contacts/manual_contacts.txt`).
- `discovered_contacts_file` : règles générées depuis `all_emails_file`
  (défaut : `output_contacts/discovered_email_contacts.txt`).
- `clean_csv_output_file` : export CSV Google Contacts (`output_contacts/google_contacts_clean.csv`).
- `clean_vcf_output_file` : export vCard 3.0 UTF-8 (`output_contacts/contacts_clean.vcf`).

### Section `[formatting]`
- `clean_phone_spaces` (`bool`, défaut `false`) : supprime les espaces dans les numéros de téléphone.
- `lowercase_emails` (`bool`, défaut `true`) : force les adresses e-mail en minuscules.
- `separator` (`str`, défaut `=`) : séparateur clé/valeur des fichiers générés.
- `merge_separator` (`str`, défaut `et`) : conjonction utilisée lors de la fusion de valeurs multiples.

### Section `[anonymizer]` (listes séparées par des virgules)
- `ignored_domains` : domaines de messagerie grand public à ne pas afficher entre parenthèses
  (défaut : `gmail, yahoo, hotmail, outlook, orange, free, sfr, laposte, icloud`).
- `entity_prefixes` : préfixes identifiant une personne morale ou structure plutôt qu'un individu
  (défaut : `cabinet, mairie, clinique, hopital, pharmacie, laboratoire, banque, sarl, sas`).
- `company_keywords` : mots-clés sectoriels classant un libellé en enseigne/société
  (défaut : `immobilier, communication, conseil, assurance, banque, sante, services`).
- `extra_locations` : communes ou lieux supplémentaires à abréger par leur initiale
  en complément de `locations_file` et du catalogue géographique intégré (défaut : vide).

### Section `[domain_aliases]`
- Paires `racine_domaine = Libellé Lisible` permettant de renommer un domaine professionnel
  affiché entre parenthèses (ex. `mon-cabinet = Cabinet Conseil`).

## 3. Format de `excluded_contacts_file` (suppression de contacts)
- Fichier UTF-8, une entrée par ligne (lignes vides et `# ...` ignorées).
- Accepte une coordonnée brute (`06 11 22 33 44`, `+32470...`, `jean+alias@ex.fr`),
  un libellé (`Jean Dupont`) ou une ligne complète `Coordonnée = Alias`.
- Canonisation automatique (téléphones FR/INTL, suppression `+alias` e-mail, casse/accents).
- Toute entrée correspondante est ignorée lors de `ContactsPipelineRunner.run_all()` et
  `CleanContactsExporter.export_all()`.

## 4. API Python publique (`contact_normalizer`)

### `contact_normalizer.ContactsConfig` (`config_manager.py`)
- `ContactsConfig(config_path: str = "config.ini")` : charge et résout les chemins, dictionnaires
  lexicaux, règles d'anonymisation, `excluded_contacts_file` et `overrides_file`.
- `get_csv_files() -> List[str]` : retourne les chemins absolus triés des fichiers `.csv` et `.vcf`
  présents dans `csv_directory` (filtrés par `csv_prefixes` si défini).
- `is_contact_excluded(coordinate: str, label: str = "") -> bool` : retourne `True` si la coordonnée
  canonisée ou le libellé normalisé figure dans `excluded_contacts_file`.
- `load_overrides() -> Dict[str, Any]` : retourne `{"merges": {...}, "splits": {...}}` depuis
  `overrides_file`.

### `contact_normalizer.ContactsPipelineRunner` (`pipeline_runner.py`)
- `ContactsPipelineRunner(config: ContactsConfig)` : instancie l'orchestrateur du pipeline.
- `run_all() -> int` : exécute la suggestion des prénoms inédits, l'extraction CSV/vCard
  (en filtrant les exclusions), l'anonymisation avec résolution des homonymes et le dédoublonnage
  trié vers `inverted_output_file` ; retourne le nombre de coordonnées uniques indexées.

### `contact_normalizer.CleanContactsExporter` (`clean_exporter.py`)
- `CleanContactsExporter(config: ContactsConfig)` : instancie l'exportateur nominatif nettoyé.
- `build_clean_records() -> List[Dict[str, Any]]` : construit les fiches propres et fusionnées
  (hors `excluded_contacts_file`, avec application de `overrides_file` et métadonnées riches
  `org_name`, `title`, `birthday`, `address`, `notes`, `website`).
- `export_all() -> Tuple[int, str, str]` : génère simultanément le CSV Google Contacts et le
  vCard 3.0 UTF-8, et retourne `(nombre_fiches, chemin_csv, chemin_vcf)`.
- `normalize_ui_items_to_records(items: List[Dict[str, Any]], allowed_decisions: Optional[Set[str]] = None) -> List[Dict[str, Any]]` :
  convertit une liste de fiches GUI filtrées par statut (`"keep"`, `"undecided"`) en enregistrements
  enrichis depuis les carnets sources.
- `export_records(records: List[Dict[str, Any]], target_path: str, fmt: str = "google_csv") -> int` :
  exporte vers `"google_csv"`, `"outlook_csv"` (`;` UTF-8 BOM) ou `"vcard"`.

### `contact_normalizer.ContactGroupingService` (`contact_grouping_service.py`)
- `ContactGroupingService(paths: Dict[str, str])` : gère la fusion (`merge_contact_items`),
  la défusion (`split_contact_item`) et l'application des règles (`apply_overrides_to_items`)
  sur les fiches de contacts avec synchronisation dans `contacts_overrides.json` et `contacts.txt`.

### `contact_normalizer.DiscoveredEmailContactsBuilder` (`discovered_contacts_builder.py`)
- `DiscoveredEmailContactsBuilder(config: Any)` : enrichit `discovered_email_contacts.txt`
  (`build_or_update() -> Tuple[int, int]`) depuis `all_emails_file` en attribuant `Contact_Mail_XXX`
  aux adresses non techniques absentes des carnets.

### `contact_normalizer.catalog_parser`
- `CONTACT_HEADER_HINTS`, `build_person_initial_alias(first_name, last_name, fallback="") -> str`,
  `is_phone_or_email_col(col_name: str) -> bool`,
  `parse_catalog_file_to_mapping(source_file: str, ini_path: str, mapping_data: Dict[str, Any]) -> None`,
  `record_mapping_entry(mapping_data, key, alias, real_name, source_tag) -> None`.

### `contact_normalizer.VCardContactsReader` & `GoogleContactsReader`
- `parse_file(file_path: str) -> List[Tuple[str, str]]` et `parse_file_rows(file_path: str) -> List[Dict[str, str]]` :
  extraient les coordonnées, identités et champs complémentaires depuis un fichier `.vcf` ou `.csv`.
- `GoogleContactsReader.extract_coordinates(row)` et `extract_full_name(row, emails)` : méthodes
  publiques d'extraction unifiées.

### `contact_normalizer.SharedCoreUtils` (`core_utils.py`)
- `normalize_identifier(raw_text: str) -> str`, `normalize_phone_identifier(raw_text: str) -> str`,
  `normalize_email_alias(email: str, lowercase: bool = True) -> str`,
  `normalize_compact_text(text: str) -> str`, `normalize_token(text: str) -> str`,
  `normalize_word(word: str) -> str`,
  `atomic_write_text(target_path: str, content: str, encoding: str = "utf-8") -> None`.
