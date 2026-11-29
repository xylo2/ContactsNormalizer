# ContactsNormalizer

Librairie Python hors-ligne (**GNU GPL v3**) pour normaliser, dédoublonner et anonymiser
les carnets de contacts `.csv` (Google Contacts, Microsoft 365 / Outlook FR & EN) et
`.vcf` (vCard 2.1 / 3.0 / 4.0 Apple, Android, Thunderbird).

## Installation

```bash
pip install -e .
# Avec les outils de test et de couverture :
pip install -e ".[dev]"
```

## Utilisation rapide

1. Copiez `config.example.ini` vers `config.ini` et placez vos exports `.csv` ou `.vcf`
   dans `input_contacts/`.
2. Exécutez le pipeline complet :

```bash
python run_contacts.py --config config.ini
```

## Pipeline en 3 étapes

1. **Extraction & indexation (`indexed_contacts.txt`)** :
   - Fusionne les prénoms composés, détecte les couples (`Jean et Marie`), corrige les
     inversions `Nom / Prénom` et déduit l'identité depuis l'adresse e-mail si besoin.
2. **Anonymisation (`anonymized_contacts.txt` & `contact_surnames.txt`)** :
   - Remplace les noms de famille par leur initiale (`Jean Dupont` -> `Jean D.`), résout
     les homonymes (`Jean Du.`, `Jean Du-2`), préserve les enseignes/sociétés et abrège
     les noms de villes/départements configurés.
   - Exporte les noms de famille uniques de personnes physiques dans `contact_surnames.txt`.
3. **Dédoublonnage & export unifié (`contacts.txt`)** :
   - Canonise les numéros français (`+33 6...` -> `06...`) et les alias `+...` d'e-mails,
     fusionne les doublons et écrit le catalogue final trié (`Coordonnée = Alias`).
   - Génère `suggested_first_names.txt` si des prénoms inédits absents de `prenoms.txt`
     sont détectés.
## Référentiels lexicaux (`data/`)

Placez vos listes (un mot ou expression par ligne, lignes `#` ignorées) aux chemins
configurés dans `config.ini` :

- `data/prenoms.txt` : prénoms connus (permet de distinguer personnes physiques et sociétés).
- `data/villes_masquees.txt` : communes supplémentaires à abréger (en plus des départements,
  régions et grandes villes françaises intégrés dans `geo_data.py`).
- `data/collisions_noms.txt` : noms de famille homonymes d'adjectifs/noms communs
  (ex. `grand`, `blanc`) à ne pas exporter dans `contact_surnames.txt`.
- `data/mots_exclus.txt` : termes génériques à ignorer lors de l'extraction de noms.

## Intégration avec AnonVault (`doc_anonymizer`)

`ContactsNormalizer` ne lit nativement que les carnets `.csv` et `.vcf`. Toutefois,
si le paquet `doc_anonymizer` (**AnonVault**) est installé dans le même environnement,
`run_contacts.py` exécute automatiquement en fin de pipeline :

1. **Pré-scan (`ChatContactPrescanner`)** : analyse `paths.sources_dir` (WhatsApp,
   Google Chat, Messenger, Signal, Teams, SMS `.xml`, `.vtt`, `.eml`/`.mbox`) pour
   générer `discovered_chat_contacts.txt` et `discovered_email_contacts.txt`.
2. **Fusion (`ContactCatalogMerger`)** : intègre les interlocuteurs découverts dans
   `output_contacts/contacts.txt` en résolvant les collisions d'initiales.

## Tests et qualité du code

```bash
# Exécution complète en parallèle + rapport de couverture + copie presse-papiers
python tools/run_tests_clip.py

# Exécution d'un module de test ciblé
python tools/run_tests_clip.py --module tests.test_contacts_pipeline

# Contrôle seul des en-têtes SPDX et docstrings
python tools/check_code_rules.py
