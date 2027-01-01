# Diaporama de soutenance - PrediMaint

- `index.html` : 18 diapositives autonomes (aucune police externe, aucune
  dépendance réseau, images locales dans `assets/`).
- `PrediMaint-presentation.pdf` : même contenu, export 16:9 en 18 pages.
- `assets/` : captures réelles prises sur le poste de quart, la console et
  Swagger.

## Ouvrir

Double-cliquer sur `index.html` (ou glisser le fichier dans le navigateur).
Le contenu détaillé, les notes et les 12 questions/réponses se trouvent dans
[`../docs/presentation.md`](../docs/presentation.md).

## Commandes

| Touche | Action |
|---|---|
| `←` `→` / `Espace` / `PageUp` `PageDown` | changer de diapositive |
| `Home` / `End` | première / dernière diapositive |
| `F` | plein écran |
| `N` | afficher ou masquer les notes orateur |
| `O` | sommaire cliquable des 18 diapositives |
| `Échap` | fermer le sommaire |
| `Ctrl+P` | imprimer / exporter en PDF |

## Régénérer le PDF

Avec Edge ou Chrome, depuis le dossier `Projet/presentation/` :

```bash
msedge --headless=new --disable-gpu --no-pdf-header-footer \
  --print-to-pdf=PrediMaint-presentation.pdf \
  "file:///C:/chemin/vers/Projet/presentation/index.html?export=1"
```

Ou dans le navigateur : `Ctrl+P`, format paysage, marges « aucune ».
