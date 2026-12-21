# Données

Les données brutes ne sont **pas** versionnées dans Git.

```bash
python scripts/download_data.py
```

Le script télécharge l'archive officielle UCI (AI4I 2020, licence CC BY 4.0),
vérifie son empreinte SHA-256 et écrit `data/raw/ai4i2020.csv` (10 000 lignes).

Sans réseau, le projet fonctionne avec le jeu synthétique intégré :

```bash
python scripts/train.py --synthetic
```

Le jeu synthétique imite les mécanismes de panne du vrai jeu (usure, dissipation
thermique, puissance, surcharge, panne aléatoire). Il sert aux tests et aux
démonstrations hors ligne ; les métriques obtenues ne remplacent pas celles du
vrai jeu de données.

## Versionnement avec DVC

La chaîne est décrite dans `dvc.yaml` (racine du projet) :

- étage `download` : lance `scripts/download_data.py` et produit
  `data/raw/ai4i2020.csv` ;
- étage `train` : entraîne le modèle, écrit `models/model.joblib` et
  `reports/metrics.json`.

```bash
dvc repro          # rejoue seulement ce qui a changé
dvc metrics show   # seuil, F2, rappel, Brier, ...
```

`dvc.lock` fige les empreintes des données et du modèle. Un stockage distant
S3 `stockage` est configuré dans `.dvc/config` (bucket `predimaint-dvc` sur
MinIO local, lancé par `docker compose -f docker-compose.storage.yml up -d` ;
identifiants dans `.dvc/config.local`, ignoré par Git) : `dvc push`,
`dvc status -c` et `dvc pull` synchronisent données et modèle.
`dvc repro` sait aussi tout reconstruire depuis l'URL UCI vérifiée par SHA-256.
