"""Capture l'onglet Assistant de Streamlit avec une réponse et ses sources (docs/assistant.png).

Usage : la clé est lue dans la variable MAINTAI_API_KEY (la même que votre .env local).
"""
import os
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
URL = "http://localhost:8502"

with sync_playwright() as p:
    navigateur = p.chromium.launch(headless=True)
    page = navigateur.new_page(viewport={"width": 1280, "height": 900})
    page.goto(URL, wait_until="networkidle", timeout=60000)
    page.get_by_label("URL de l'API").fill("http://127.0.0.1:8010")
    page.get_by_label("Clé API").fill(os.environ["MAINTAI_API_KEY"])
    page.keyboard.press("Enter")
    page.get_by_role("tab", name="Assistant").click()
    page.get_by_label("Votre question sur une machine ou une procédure").fill(
        "Tous les combien faut-il vidanger l'huile de la presse hydraulique ?"
    )
    page.get_by_role("button", name="Demander").click()
    # attendre la réponse (st.info) et la ligne des sources
    page.get_by_text("4 000 heures").wait_for(timeout=120000)
    page.get_by_text("Sources :").wait_for(timeout=30000)
    time.sleep(1.5)
    page.screenshot(path=str(ROOT / "docs" / "assistant.png"), full_page=True)
    texte = page.inner_text("body")
    print("Capture écrite :", ROOT / "docs" / "assistant.png")
    print("--- texte visible (extrait) ---")
    print(texte[:1200])
    navigateur.close()
