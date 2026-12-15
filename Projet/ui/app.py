"""Interface Streamlit du responsable de maintenance.

L'interface ne charge pas le modele : elle appelle l'API par HTTP. C'est
volontaire — une seule source de verite pour le scoring, et l'interface peut
tourner sur un autre poste que l'API.
"""

from __future__ import annotations

import os

import pandas as pd
import requests
import streamlit as st

API_URL = os.getenv("PREDIMAINT_API_URL", "http://localhost:8000")
API_KEY = os.getenv("PREDIMAINT_API_KEY", "")

NIVEAUX = {
    "low": ("Risque faible", "success"),
    "medium": ("Risque modere", "warning"),
    "high": ("Risque eleve", "error"),
}

st.set_page_config(page_title="PrediMaint", page_icon="⚙️", layout="centered")

st.title("PrediMaint — prediction de panne")
st.caption(
    "Aide a la decision : le score ne declenche aucun arret. "
    "Le responsable de maintenance valide l'intervention."
)

with st.sidebar:
    st.header("Connexion")
    api_url = st.text_input("URL de l'API", value=API_URL)
    api_key = st.text_input("Cle API", value=API_KEY, type="password")

    if st.button("Tester /health"):
        try:
            reponse = requests.get(f"{api_url.rstrip('/')}/health", timeout=5)
            st.json(reponse.json())
        except requests.RequestException as erreur:
            st.error(f"API injoignable : {erreur}")

with st.form("releve"):
    st.subheader("Releve de la machine")

    product_type = st.selectbox("Type de produit", ["L", "M", "H"], index=1)
    air = st.number_input("Temperature air (K)", value=298.1, step=0.1, format="%.1f")
    process = st.number_input(
        "Temperature processus (K)", value=308.6, step=0.1, format="%.1f"
    )
    rpm = st.number_input("Vitesse de rotation (tr/min)", value=1551, step=10.0)
    torque = st.number_input("Couple (N.m)", value=42.8, step=1.0, format="%.1f")
    wear = st.number_input("Usure outil (min)", value=0, step=1.0)

    envoye = st.form_submit_button("Calculer le risque")

if envoye:
    charge = {
        "product_type": product_type,
        "air_temperature_k": air,
        "process_temperature_k": process,
        "rotational_speed_rpm": rpm,
        "torque_nm": torque,
        "tool_wear_min": wear,
    }

    try:
        reponse = requests.post(
            f"{api_url.rstrip('/')}/predict",
            json=charge,
            headers={"X-API-Key": api_key},
            timeout=10,
        )
    except requests.RequestException as erreur:
        st.error(f"API injoignable : {erreur}")
    else:
        if reponse.status_code != 200:
            st.error(f"Erreur {reponse.status_code} : {reponse.text}")
        else:
            resultat = reponse.json()
            libelle, style = NIVEAUX[resultat["alert_level"]]

            col_gauche, col_droite = st.columns(2)
            col_gauche.metric(
                "Probabilite de panne",
                f"{resultat['failure_probability']:.1%}",
            )
            col_droite.metric("Seuil de decision", f"{resultat['threshold']:.1%}")

            getattr(st, style)(f"{libelle} — prediction : "
                               f"{'PANNE' if resultat['prediction'] else 'pas de panne'}")

            mode = resultat.get("likely_mode")
            if mode:
                st.info(
                    f"Mode de panne probable d'apres les seuils constructeur : {mode}. "
                    "Ce n'est pas une sortie du modele ; servez-vous-en pour consulter "
                    "la fiche de maintenance ci-dessous."
                )

            st.subheader("Variables qui pesent dans ce releve")
            facteurs = pd.DataFrame(resultat["top_factors"])
            if not facteurs.empty:
                st.bar_chart(facteurs.set_index("feature")["contribution"])
                st.dataframe(facteurs, hide_index=True, use_container_width=True)
            else:
                st.info("Aucune variable ne sort nettement de l'ordinaire.")

            st.caption(f"Version du modele : {resultat['model_version']}")

            # --- Assistant documentaire -----------------------------------
            # Appel separe : l'assistant ne refait pas de prediction, il
            # cherche la procedure dans les fiches Markdown et cite sa source.
            st.subheader("Que faire ? Assistant maintenance")
            question = st.text_input(
                "Question (symptôme, mode de panne, procédure)",
                value=(
                    f"Symptômes et procédure pour le mode {mode} ?" if mode else ""
                ),
                key="question_assistant",
            )
            if st.button("Chercher dans les fiches") and question.strip():
                try:
                    rep = requests.post(
                        f"{api_url.rstrip('/')}/assistant",
                        json={"question": question, "failure_mode": mode},
                        headers={"X-API-Key": api_key},
                        timeout=10,
                    )
                except requests.RequestException as erreur:
                    st.error(f"API injoignable : {erreur}")
                else:
                    if rep.status_code != 200:
                        st.error(f"Erreur {rep.status_code} : {rep.text}")
                    else:
                        contenu = rep.json()
                        st.write(contenu["answer"])
                        for source in contenu["sources"]:
                            st.caption(
                                f"Source : {source['document']} > {source['section']} "
                                f"(score {source['score']})"
                            )
