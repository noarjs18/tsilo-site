# Site Tsilo AI

Site vitrine de Tsilo AI, publié avec GitHub Pages sur https://tsilo.fr

- `index.html` : le site en français. C'est la source : on modifie toujours cette page.
- `en/ es/ pt/ de/ it/ nl/ ar/ zh/ ja/` : pages traduites, fabriquées par le script. Ne pas les modifier à la main.
- `i18n/langues.json` : la liste des langues ; `i18n/xx.json` : les textes traduits.
- `media/` : vidéo (version ordinateur et version téléphone), images, police et logo.

Après chaque changement dans `index.html` : `python3 i18n/build.py`.
Si un texte n'est pas encore traduit, le script s'arrête et dit lequel.
Dans le JavaScript de la page, les textes à traduire s'écrivent `_('texte')`.

Ajouter une langue : une ligne dans `i18n/langues.json`, un fichier `i18n/xx.json`, puis relancer le script.
