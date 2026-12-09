# Donnees

Les donnees brutes ne sont **pas** versionnees dans Git.

```bash
python scripts/download_data.py
```

Le script telecharge l'archive officielle UCI (AI4I 2020, licence CC BY 4.0),
verifie son empreinte SHA-256 et ecrit `data/raw/ai4i2020.csv` (10 000 lignes).

Sans reseau, le projet fonctionne avec le jeu synthetique integre :

```bash
python -m predimaint.train --synthetic
```

Le jeu synthetique imite les mecanismes de panne du vrai jeu (usure, dissipation
thermique, puissance, surcharge, panne aleatoire). Il sert aux tests et aux
demonstrations hors ligne ; les metriques obtenues ne remplacent pas celles du
vrai jeu de donnees.

## Versionnement prevu

DVC est prevu pour versionner les donnees et les modeles sans les mettre dans
Git. La commande de reference sera :

```bash
dvc add data/raw/ai4i2020.csv
```

Tant que le volume reste petit, le script de telechargement suffit.
