# ContactsNormalizer

[![CI](https://github.com/xylo2/ContactsNormalizer/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/xylo2/ContactsNormalizer/actions/workflows/ci.yml)

Librairie Python hors-ligne (**GNU GPL v3**) pour normaliser, dédoublonner et anonymiser
les carnets de contacts `.csv` (Google Contacts, Microsoft 365 / Outlook FR & EN) et
`.vcf` (vCard 2.1 / 3.0 / 4.0 Apple, Android, Thunderbird).

Cette librairie est utilisée comme moteur de normalisation des contacts dans l'application
**[AnonVault — Pièces protégées](https://github.com/xylo2/Anonymizer)**.

## Installation

```bash
pip install -e .
# Avec les outils de test et de couverture :
pip install -e ".[dev]"
```

## Deux modes d'utilisation (`config.ini`)

1. **Piloté par [AnonVault](https://github.com/xylo2/Anonymizer) (recommandé)** :
   - Vous n'avez pas besoin de créer `config.ini` manuellement dans ce dépôt.
   - À chaque création d'affaire dans AnonVault, l'application génère et alimente
     automatiquement un `config.ini` isolé dans `dossiers/<Nom_Affaire>/config.ini`
     (chemins d'import `.csv`/`.vcf`, communes masquées, sorties) puis exécute
     `ContactsNormalizer` avec `--config dossiers/<Nom_Affaire>/config.ini`.
2. **En autonomie (ligne de commande)** :
   - Copiez `config.example.ini` vers `config.ini`, placez vos exports `.csv` ou `.vcf`
     dans `input_contacts/`, puis lancez :

```bash
python run_contacts.py --config config.ini
```

## Export nominatif corrigé (Google Contacts & messagerie SMS)

Pour nettoyer, dédoublonner et préparer vos contacts corrigés en vue d'une réimportation
dans Google Contacts, Android/iOS (messagerie SMS) ou Thunderbird, ajoutez `--export-clean` :

```bash
python run_contacts.py --config config.ini --export-clean
```

Deux fichiers prêts à importer sont générés :
- `output_contacts/google_contacts_clean.csv` (format officiel Google Contacts CSV)
- `output_contacts/contacts_clean.vcf` (format universel vCard 3.0 UTF-8 pour mobile/SMS)

> **Précaution et vérification avant remplacement** :
> 1. **Conservez votre sauvegarde** : gardez précieusement votre export d'origine
>    (`.csv` ou `.vcf`) dans un dossier sûr avant toute modification en ligne.
> 2. **Contrôlez le volume et les colonnes** : ouvrez `google_contacts_clean.csv` dans un
>    tableur (LibreOffice Calc, Excel) pour vérifier le nombre total de fiches et l'alignement
>    des colonnes (`Given Name`, `Family Name`, `Phone 1 - Value`, `E-mail 1 - Value`).
> 3. **Vérifiez les cas particuliers** : relisez notamment les fiches de sociétés/enseignes
>    (`Organization 1 - Name`), les contacts couples, les homonymes et les accents.
> 4. **Testez sans écraser** : dans Google Contacts, importez d'abord le fichier sous un
>    libellé temporaire (ex. *Import_Propre*) afin de contrôler le rendu et d'utiliser la
>    fonction native *Fusionner et corriger* avant de supprimer d'éventuels anciens doublons.
## Pipeline en 3 étapes

1. **Extraction & indexation (`indexed_contacts.txt`)** :
   - Fusionne les prénoms composés, détecte les couples (`Jean et Marie`), corrige les
     inversions `Nom / Prénom` et déduit l'identité depuis l'adresse e-mail si besoin.
   - Ignore automatiquement les coordonnées ou libellés inscrits dans
     `excluded_contacts_file` (`output_contacts/excluded_contacts.txt`), afin qu'un
     contact supprimé ne réapparaisse pas lors des régénérations futures.
2. **Anonymisation (`anonymized_contacts.txt` & `contact_surnames.txt`)** :
   - Remplace les noms de famille par leur initiale (`Jean Dupont` -> `Jean D.`), résout
     les homonymes (`Jean Du.`, `Jean Du-2`), préserve les enseignes/sociétés et abrège
     les noms de villes/départements configurés.
   - Exporte les noms de famille uniques de personnes physiques dans `contact_surnames.txt`.
3. **Dédoublonnage & export unifié (`contacts.txt`)** :
   - Canonise les numéros français (`+33 6...` -> `06...`), les numéros internationaux
     (`0032...` -> `+32...`) et les alias `+...` d'e-mails, fusionne les doublons et
     écrit le catalogue final trié (`Coordonnée = Alias`).
   - Génère `suggested_first_names.txt` si des prénoms inédits absents de `prenoms.txt`
     sont détectés.

## Référentiels lexicaux (`data/`)

- `data/prenoms.txt` : prénoms connus (permet de distinguer personnes physiques et sociétés).
- `data/villes_masquees.txt` : communes supplémentaires à abréger (en plus des départements,
  régions et grandes villes françaises intégrés dans `geo_catalog_data.py et geo_cities_data.py`).
- `data/collisions_noms.txt` : noms de famille homonymes d'adjectifs/noms communs
  (ex. `grand`, `blanc`) à ne pas exporter dans `contact_surnames.txt`.
- `data/mots_exclus.txt` : termes génériques à ignorer lors de l'extraction de noms.

## Documentation d'interface

Consultez [docs/CONTACTS_NORMALIZER_INTERFACE.md](docs/CONTACTS_NORMALIZER_INTERFACE.md)
pour les contrats d'interface CLI, les clés `config.ini`, le format de
`excluded_contacts_file` et l'API Python publique.

## Tests et qualité du code

```bash
python tools/run_tests_clip.py
