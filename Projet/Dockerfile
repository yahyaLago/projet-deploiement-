# Image du service : API FastAPI (et la meme image sert a l'interface Streamlit
# via la commande surchargee dans docker-compose.yml).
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
COPY src ./src
COPY ui ./ui
COPY docs/fiches ./docs/fiches

RUN useradd --create-home --uid 1000 appuser
USER appuser

EXPOSE 8000

# La commande est surchargee pour l'interface Streamlit dans compose.
CMD ["uvicorn", "predimaint.api:app", "--host", "0.0.0.0", "--port", "8000"]
