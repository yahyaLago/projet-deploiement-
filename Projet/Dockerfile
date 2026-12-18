# Image du service : API FastAPI (le conteneur `ui` a sa propre image,
# construite depuis Dockerfile.ui).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

# Les dependances d'abord : la couche est reutilisee tant que requirements
# ne change pas.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Le code applicatif seulement. Ni tests, ni donnees, ni MLflow dans l'image.
# Les fiches de maintenance sont embarquees : l'assistant documentaire les lit
# au demarrage (pas de volume a monter pour elles).
COPY pyproject.toml ./
COPY src ./src
# Installe le paquet et sa commande `predimaint-predict` sans retelecharger les
# dependances deja presentes via requirements.txt.
RUN pip install --no-cache-dir --no-deps .
COPY docs/fiches ./docs/fiches

RUN useradd --create-home --uid 1000 appuser \
    && mkdir -p logs index data/raw \
    && chown -R appuser:appuser logs index
USER appuser

EXPOSE 8000

# La commande lance le service d'API (le compose surcharge aussi la commande
# du service ui, construite depuis Dockerfile.ui).
CMD ["uvicorn", "predimaint.api:app", "--host", "0.0.0.0", "--port", "8000"]
