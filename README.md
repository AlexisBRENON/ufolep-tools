# Répertoire gym UFOLEP — programme technique 2026

Ouvrir **`docs/index.html`** dans un navigateur. Les huit pages d’agrès, les illustrations et Bootstrap sont inclus. La consultation fonctionne sans installation et sans serveur. Une connexion n’est nécessaire que pour ouvrir la brochure complète : les liens **PDF, p. …** pointent vers [sa version en ligne](https://ufolep-my.sharepoint.com/:b:/g/personal/sdesmots_ufolep_org/IQCJt9fNubIQTpoIMNuzoiEZASDlKdJS0Y5hR3i1GEiSrpM?e=Hu3lDu). Le numéro de page reste affiché, car la visionneuse en ligne peut ignorer l’ancre `#page=`.

Sur l’accueil, choisir un agrès ou rechercher un élément par nom ou numéro. Sur sa page, ouvrir une évolution pour consulter ses exigences. Chaque arche présente les dessins à l’endroit, à côté de leur libellé. Sur grand écran, le survol ou la navigation au clavier affiche un aperçu plus grand à côté de la liste. Un clic ou un appui sur le dessin l’agrandit, y compris sur téléphone. **Voir l’arche illustrée** ouvre la planche originale avec ses paliers.

## Source et lecture des fiches

- Source : programme technique UFOLEP de gymnastique artistique, édition 2026. La brochure associe des pages datées de septembre, octobre et novembre.
- Les étiquettes GAF (rose) et GAM (bleu) reprennent les dégradés de la page 7. Les fiches mixtes portent les deux étiquettes. Sur le sol et le saut, le sélecteur **Tous / GAF / GAM** filtre les exigences par niveau. Il partage son choix avec celui de l’accueil, mémorisé dans le navigateur. Les fiches mixtes restent visibles pour les deux disciplines. Les autres agrès n’ont qu’une discipline et n’affichent pas ce sélecteur. Le liseré des agrès reprend la couleur du bandeau de leurs arches : il identifie l’agrès, pas la discipline ni le palier.
- Les données `programme.json` proviennent des doubles pages d’exigences (pages **26 à 34 du fichier PDF**). Le saut a son propre barème. Les couleurs des paliers autorisés et valorisables restent visibles sur les extraits originaux.
- Les données `arches.json` indexent les planches illustrées (pages **35 à 75 du fichier PDF**). Chaque entrée indique son `palier` : PR (pré-requis), P1 à P7, ou Nomade. Au saut, les pré-requis sont précisés de PR1 à PR4. Le palier vient de la position de l’élément dans l’arche ou dans le bandeau inférieur, pas de son numéro. Il est visible dans la liste, l’aperçu et les résultats de recherche. Par exemple, `anneaux P7` retrouve les éléments P7 des anneaux.
- `elements.json` associe chaque entrée de l’index à son dessin individuel dans `elements/`. Une entrée sans illustration dans la brochure reste consultable par son libellé.
- Les numéros imprimés ne suivent pas toujours l’ordre des pages du PDF. Les liens **PDF, p. …** désignent la page du fichier, pas le numéro imprimé.
- Seule l’édition 2026 est publiée. L’ancienne brochure GAM reste consultable dans [l’historique Git](https://github.com/AlexisBRENON/ufolep-tools/tree/4277224/docs).

## Génération et vérification

Les fichiers HTML de l’édition 2026 sont livrés déjà générés. Pour les reconstruire après une modification des données ou des gabarits :

```sh
python tools/build_brochure.py
python tests/check_edition.py
```

Le générateur utilise la bibliothèque standard de Python. Les chemins sont relatifs pour fonctionner aussi bien depuis un fichier local que sous `/ufolep-tools/` sur GitHub Pages. GitHub Pages publie directement le dossier `docs/` de `main`, sans Jekyll.

Pour tester la navigation dans Chromium (version locale) :

```sh
uv run --no-project --with playwright python tests/test_brochure_2026.py
```

Pour refaire l’extraction de **cette édition** depuis le PDF :

```sh
python tools/prepare_edition.py "/chemin/vers/Programme Technique UFOLEP.pdf"
uv run tools/extract_programme.py docs/assets/2026/programme-technique.pdf
uv run tools/extract_arches.py docs/assets/2026/programme-technique.pdf
uv run tools/extract_arches.py docs/assets/2026/programme-technique.pdf --check
uv run tools/extract_elements.py docs/assets/2026/programme-technique.pdf
python tools/build_brochure.py
python tests/check_edition.py
```

La préparation utilise Poppler (`pdftocairo`) et npm ; la version et l’intégrité de Bootstrap viennent de `docs/package-lock.json`. L’option `--check` compare les références, les repères et les pixels des planches avec le PDF. Vérifier la mise en page avant d’utiliser ces scripts pour une autre brochure.
