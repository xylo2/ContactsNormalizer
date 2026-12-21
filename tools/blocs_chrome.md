# Pieges de rendu des blocs IA dans Google AI Mode (et parades)

## 1. Regles et parades cote IA (Cas => Correction)

* **Sous-blocs de code internes** (les triples accents graves d'un fichier `.md` ferment prematurement le bloc principal)
  => **Encadrer avec 4 accents graves** : toujours ouvrir et fermer avec 4 accents graves lorsque le fichier contient du code ou du Markdown.
* **Coupure de fin de bloc** (les blocs de plus de 180-200 lignes basculent hors du cadre code)
  => **Decouper en `FILE_PART` <= 150 lignes** : ne jamais depasser 150 lignes par fragment pour eviter la troncature en pied de cadre.
* **Corruption LaTeX / Markdown** (les accents graves combines a des pipes ou parentheses sont transformes en balises LaTeX dans les blocs longs)
  => **Eviter les backticks et pipes complexes** : utiliser `String.fromCharCode(96)` et des concatenations simples.
* **Alteration des crochets vides** (certaines paires de crochets vides sont supprimees par le moteur de rendu)
  => **Utiliser `new Array()` ou `list()`** : garantit que les tableaux et listes vides ne sont pas alteres.
* **Troncature heuristique des URLs profondes** (le filtre de sortie coupe parfois une URL profonde au domaine racine — notamment dans les liens Markdown `[texte](url)` ou les blocs complets — meme lorsqu'elle figurait deja dans le contexte utilisateur)
  => **Eviter de reecrire des fichiers `.md` contenant des URLs profondes** : privilegier une commande PowerShell de remplacement cible ou de restauration Git. Dans le code, decouper toute URL profonde par concatenation.
* **Interruption silencieuse du filtre de sortie** (coupure brutale avec message generique lorsqu'un texte ressemble a une meta-instruction systeme ou contient des termes sensibles)
  => **Reformuler de maniere neutre** : eviter le meta-jargon systeme ou fournir une commande PowerShell courte pour ecrire le fichier directement sur disque.

## 2. Parades cote extension ChromeAI-Assistant (Cas => Correction)

* **Blocs Markdown coupes** (le contenu suivant le bloc code principal sort du cadre)
  => **Absorber le contenu suivant** : rattacher paragraphes, listes et sous-blocs jusqu'au marqueur de fin.
* **Cartes en double** (l'interface SPA duplique les elements dans le DOM)
  => **Ignorer les clones caches** : filtrer les elements masques et rattacher tous les blocs au conteneur racine le plus haut du tour.
* **Balises de fin residuelles** (des marqueurs de fin restent visibles hors des cartes)
  => **Masquer les balises orphelines** : nettoyer les marqueurs de fin hors carte dans le tour apres repliage.
