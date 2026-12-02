# Image de MaintAI : le code et les bibliothèques figées.
# Le modèle, les relevés et la clé API n'y entrent pas : ils arrivent au lancement.
# Construire : docker build -t maintai:0.4.0 .
#
# Chaque instruction crée une couche. Au build suivant, Docker réutilise
# toutes les couches jusqu'à la première qui a changé (journal : CACHED).

# Point de départ : le même Python que sur les PC, en version légère.
FROM python:3.11-slim

# Dossier courant dans l'image. Les chemins des COPY sont relatifs à /app.
WORKDIR /app

# Bibliothèques avant le code. Cette étape est lente et change rarement :
# tant que requirements-docker.txt ne bouge pas, elle reste en cache.
# --no-cache-dir : pip ne garde pas les archives, l'image reste plus petite.
# Les versions sont figées (==), dont scikit-learn==1.8.0, celle du modèle.
COPY requirements-docker.txt .
RUN pip install --no-cache-dir -r requirements-docker.txt

# Le code seulement. Modifier maintai/ ou ui/ ne relance pas pip install.
COPY maintai maintai
COPY ui ui

# Où le programme cherche le modèle et le CSV une fois le conteneur lancé.
# Ces dossiers sont vides dans l'image : un volume les remplit au démarrage.
ENV MAINTAI_MODELS_DIR=/app/models
ENV MAINTAI_DATA_PATH=/app/data/sensors.csv

# Indique que l'API parle sur le port 8000.
# EXPOSE ne publie pas le port sur le PC : c'est l'option -p de docker run.
EXPOSE 8000

# Commande de démarrage, en liste JSON (pas de shell intermédiaire).
# 0.0.0.0 : écouter toutes les adresses du conteneur, pour que le port
# publié sur le PC atteigne uvicorn.
# 127.0.0.1 n'écouterait que l'intérieur du conteneur : le PC n'aurait pas de réponse.
CMD ["uvicorn", "maintai.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
