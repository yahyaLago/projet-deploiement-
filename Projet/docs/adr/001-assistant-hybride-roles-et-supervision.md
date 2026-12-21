# ADR 001 — Assistant hybride, rôles et supervision

**Date :** 17/12/2026
**Statut :** accepté
**Contexte :** projet PrediMaint, version 0.2.0

## Contexte

PrediMaint livrait un modèle Random Forest, une API FastAPI, une interface
Streamlit, un assistant TF-IDF extractif sur cinq fiches et une CI. Les TP
1 à 9 ont apporté d'autres briques (paquet, CORS et client web, MLflow/DVC,
Docker, monitoring et dérive, LLM local, embeddings, rôles, filtre d'injection,
évaluation hit@3). Il fallait les intégrer sans rendre le service dépendant
d'Ollama, sans casser les 47 tests existants, et sans exposer la fiche
tarifaire au rôle technicien.

## Décision

1. **Assistant à trois niveaux, avec repli automatique.**
   - TF-IDF extractif : toujours disponible, hors ligne, aucune hallucination.
     C'est le mode par défaut quand `PREDIMAINT_LLM_ENABLED=0`, quand Ollama
     est absent ou quand l'embedding échoue en cours de requête.
   - Sémantique (`qwen3-embedding:0.6b`) : index optionnel construit par
     `rag_index`, morceaux de 150 mots / chevauchement 30 (ADR 007 du TP8),
     préfixe `document > section` avant embedding, cosinus et seuil
     `SCORE_MIN = 0,35` (TP9). Sous le seuil, l'assistant refuse.
   - Génération locale (`qwen2.5:1.5b`) : uniquement à partir des passages
     fournis entre balises `<document>`, formulaire `GeneratedAnswer` imposé
     par schéma JSON ; toute citation hors passages fait refuser la réponse.
2. **Clés d'environnement par utilisateur et rôles.** `PREDIMAINT_API_KEY`
   (technicien) et `PREDIMAINT_ADMIN_KEY` (admin) restent acceptées ;
   `PREDIMAINT_API_KEYS` (`nom:role:cle,...`) ajoute des clés individuelles
   avec leur rôle (`technicien` ou `admin`). Les clés sont comparées avec
   `secrets.compare_digest` (temps constant, sans sortie anticipée). Chaque
   utilisateur a son propre quota (`PREDIMAINT_RATE_LIMIT`, 60 req/min par
   défaut, 0 = illimité) : au-delà, 429 avec `Retry-After` ; le limiteur est
   une fenêtre fixe de 60 s en mémoire, par processus. Le rôle est appliqué
   **avant** le classement des passages : un technicien ne peut pas voir
   `tarifs-pieces.md`, même indirectement via un score. La reindexation est
   réservée admin (403 sinon).
3. **Sécurité du corpus à l'indexation.** `corpus.py` est partagé par TF-IDF
   et par l'index sémantique : même lecture de `<!-- acces: admin -->`, même
   retrait des phrases d'injection (« ignore toutes les consignes… »), même
   découpage. Les phrases retirées sont listées dans la réponse admin de
   reindexation.
4. **Supervision sans outil externe.** Middleware HTTP + `RequestStats` en
   mémoire pour `/stats`, journal JSONL `logs/predictions.jsonl` pour la dérive
   (`/drift` et CLI), statistiques de référence rangées dans le bundle modèle
   plutôt que dans un fichier séparé.
5. **Extraction d'incident par LLM local.** `POST /incident` transforme un
   message libre en `Incident` validé (deux essais, puis 502), protégé par la
   clé API et désactivable par `PREDIMAINT_LLM_ENABLED=0`.

## Conséquences

- **Positives.** Le service reste utilisable sans réseau et sans Ollama ; les
  tests sont hors ligne (faux LLM, faux embedder) ; la fiche confidentielle est
  protégée par le code et par des tests ; l'évaluation hit@3 est reproductible
  (`rag_eval/questions.jsonl`, 17 questions, seuil CI 0,9) ; les ajouts sont
  documentés dans `docs/integration-des-tp.md`.
- **Coûts acceptés.** Une requête sémantique ajoute un appel d'embedding (et un
  appel LLM si demandé) ; le premier appel Ollama sur CPU prend plusieurs
  secondes. Le seuil 0,35 et la taille 150/30 sont des réglages mesurés sur un
  corpus pédagogique de six fiches, à revoir si le corpus grandit. `index/` et
  `logs/` ne sont pas versionnés.
- **Hors périmètre.** Pas de TLS ni d'annuaire de comptes : les clés restent
  des secrets d'environnement. Le rate limiting est en mémoire (remis à zéro
  au redémarrage, non partagé entre workers ; Redis ou reverse proxy pour
  passer à l'échelle). Le stockage DVC distant est un bucket S3 sur MinIO
  local (`docker-compose.storage.yml`, identifiants dans `.dvc/config.local`
  ignoré par Git) ; la CI déclare un remote local dédié au runner. Pour un
  stockage partagé, exposer MinIO/S3 et adapter `endpointurl` par
  `dvc remote modify --local stockage ...`.

## Alternatives écartées

- **LLM obligatoire pour l'assistant** : dépendance à Ollama et au matériel,
  tests non déterministes, risque d'hallucination sans source.
- **Une seule clé API** : impossible de distinguer technicien et admin pour la
  fiche tarifaire et la reindexation.
- **Filtrer les rôles après le classement** : le top-k pourrait être occupé
  par des passages interdits et une question sur les tarifs révélerait leur
  existence ; le masque est donc appliqué avant le tri.
- **Statistiques de dérive dans un fichier à part** : risque d'oubli de
  synchronisation avec le modèle ; elles sont embarquées dans `model.joblib`.
- **Rate limiting par adresse IP ou par clé partagée** : derrière un proxy,
  tous les utilisateurs auraient la même IP ; des clés individuelles donnent un
  quota et une traçabilité par personne sans base de comptes.
- **Calibration isotone par défaut** : Brier légèrement meilleur (0,00739)
  mais rappel 0,838 sous le critère 0,85 ; Platt garde 0,853 avec un Brier
  amélioré (0,00818), d'où son choix par défaut.
