"""Interface Streamlit du responsable de maintenance.

L'interface ne charge ni modele ni index : elle appelle l'API par HTTP. C'est
volontaire — une seule source de verite pour le scoring et l'assistant, et
l'interface peut tourner sur un autre poste que l'API.

Quatre onglets :
- Prediction : releve de capteurs, score, facteurs, mode probable, assistant ;
- Incident : message libre -> incident structure par le LLM local (TP8) ;
- Donnees : apercu du jeu AI4I (TP3) ;
- Supervision : /health, /model, /stats et derive des entrees (TP7).
"""

from __future__ import annotations

import os

import pandas as pd
import requests
import streamlit as st

API_URL = os.getenv("PREDIMAINT_API_URL", "http://localhost:8000")
API_KEY = os.getenv("PREDIMAINT_API_KEY", "")
ADMIN_KEY = os.getenv("PREDIMAINT_ADMIN_KEY", "")

NIVEAUX = {
    "low": ("Risque faible", "success"),
    "medium": ("Risque modere", "warning"),
    "high": ("Risque eleve", "error"),
}


def _base(api_url: str) -> str:
    return api_url.rstrip("/")


def _headers(cle: str) -> dict[str, str]:
    return {"X-API-Key": cle or ""}


def _get(api_url: str, chemin: str, params: dict | None = None) -> requests.Response:
    return requests.get(f"{_base(api_url)}{chemin}", params=params, timeout=10)


def _post(
    api_url: str, chemin: str, charge: dict, cle: str, timeout: float = 30
) -> requests.Response:
    return requests.post(
        f"{_base(api_url)}{chemin}",
        json=charge,
        headers=_headers(cle),
        timeout=timeout,
    )


def _afficher_erreur(reponse: requests.Response) -> None:
    st.error(f"Erreur {reponse.status_code} : {reponse.text}")


st.set_page_config(page_title="PrediMaint", page_icon="⚙️", layout="wide")

st.title("PrediMaint — prediction de panne et assistant maintenance")
st.caption(
    "Aide a la decision : le score ne declenche aucun arret. "
    "Le responsable de maintenance valide l'intervention."
)

with st.sidebar:
    st.header("Connexion")
    api_url = st.text_input("URL de l'API", value=API_URL)
    api_key = st.text_input("Cle API (technicien)", value=API_KEY, type="password")
    admin_key = st.text_input(
        "Cle admin (optionnelle)", value=ADMIN_KEY, type="password"
    )

    if st.button("Tester /health"):
        try:
            st.json(_get(api_url, "/health").json())
        except requests.RequestException as erreur:
            st.error(f"API injoignable : {erreur}")

    st.caption(
        "Ollama est optionnel : sans LLM local, l'assistant renvoie l'extrait "
        "source (recherche TF-IDF hors ligne)."
    )

onglet_prediction, onglet_incident, onglet_donnees, onglet_supervision = st.tabs(
    ["Prédiction", "Incident", "Données", "Supervision"]
)

# ---------------------------------------------------------------------------
# Onglet Prediction
# ---------------------------------------------------------------------------
with onglet_prediction:
    with st.form("releve"):
        st.subheader("Releve de la machine")

        product_type = st.selectbox("Type de produit", ["L", "M", "H"], index=1)
        air = st.number_input("Temperature air (K)", value=298.1, step=0.1, format="%.1f")
        process = st.number_input(
            "Temperature processus (K)", value=308.6, step=0.1, format="%.1f"
        )
        rpm = st.number_input("Vitesse de rotation (tr/min)", value=1551.0, step=10.0)
        torque = st.number_input("Couple (N.m)", value=42.8, step=1.0, format="%.1f")
        wear = st.number_input("Usure outil (min)", value=0.0, step=1.0)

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
            reponse = _post(api_url, "/predict", charge, api_key)
        except requests.RequestException as erreur:
            st.error(f"API injoignable : {erreur}")
        else:
            if reponse.status_code != 200:
                _afficher_erreur(reponse)
            else:
                st.session_state["prediction"] = reponse.json()

    resultat = st.session_state.get("prediction")
    if resultat:
        libelle, style = NIVEAUX[resultat["alert_level"]]

        col_gauche, col_droite = st.columns(2)
        col_gauche.metric(
            "Probabilite de panne", f"{resultat['failure_probability']:.1%}"
        )
        col_droite.metric("Seuil de decision", f"{resultat['threshold']:.1%}")

        getattr(st, style)(
            f"{libelle} — prediction : "
            f"{'PANNE' if resultat['prediction'] else 'pas de panne'}"
        )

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

        # --- Assistant documentaire ---------------------------------------
        st.subheader("Que faire ? Assistant maintenance")
        question = st.text_input(
            "Question (symptome, mode de panne, procedure)",
            value=(
                f"Symptomes et procedure pour le mode {mode} ?" if mode else ""
            ),
            key="question_assistant",
        )
        use_llm = st.checkbox(
            "Reponse redigee par le LLM local (Ollama) si disponible",
            value=True,
            key="use_llm_assistant",
        )
        if st.button("Chercher dans les fiches") and question.strip():
            try:
                rep = _post(
                    api_url,
                    "/assistant",
                    {
                        "question": question,
                        "failure_mode": mode,
                        "use_llm": use_llm,
                    },
                    api_key,
                    timeout=300,
                )
            except requests.RequestException as erreur:
                st.error(f"API injoignable : {erreur}")
            else:
                if rep.status_code != 200:
                    _afficher_erreur(rep)
                else:
                    contenu = rep.json()
                    if contenu.get("refused"):
                        st.warning(contenu["answer"])
                    else:
                        st.write(contenu["answer"])
                    for source in contenu["sources"]:
                        st.caption(
                            f"Source : {source['document']} > {source['section']} "
                            f"(score {source['score']}, acces {source.get('acces', 'tous')})"
                        )
                    st.caption(
                        f"Role : {contenu.get('role')} · recherche : "
                        f"{contenu.get('retrieval')} · redigee par LLM : "
                        f"{'oui' if contenu.get('generated') else 'non'}"
                    )

# ---------------------------------------------------------------------------
# Onglet Incident (LLM local, TP8)
# ---------------------------------------------------------------------------
with onglet_incident:
    st.subheader("Message libre d'un technicien")
    st.caption(
        "Le LLM local extrait la machine, le symptome, l'urgence et la temperature "
        "dans un formulaire verifie (Pydantic). Necessite Ollama."
    )
    message = st.text_area(
        "Message",
        value="La presse 3 chauffe, 85 °C, et vibre fort depuis ce matin.",
        key="message_incident",
    )
    if st.button("Extraire l'incident"):
        try:
            rep_incident = _post(
                api_url, "/incident", {"message": message}, api_key, timeout=300
            )
        except requests.RequestException as erreur:
            st.error(f"API injoignable : {erreur}")
        else:
            if rep_incident.status_code != 200:
                _afficher_erreur(rep_incident)
            else:
                st.json(rep_incident.json())

# ---------------------------------------------------------------------------
# Onglet Donnees (TP3)
# ---------------------------------------------------------------------------
with onglet_donnees:
    st.subheader("Apercu du jeu AI4I 2020")
    try:
        rep_donnees = _get(api_url, "/dataset/summary")
    except requests.RequestException as erreur:
        st.error(f"API injoignable : {erreur}")
    else:
        if rep_donnees.status_code != 200:
            st.info(rep_donnees.text)
        else:
            apercu = rep_donnees.json()
            col1, col2 = st.columns(2)
            col1.metric("Cycles machine", f"{apercu['rows']:,}".replace(",", " "))
            col2.metric("Taux de pannes", f"{apercu['failure_rate']:.2%}")
            stats = pd.DataFrame(apercu["numeric"]).T.reset_index()
            stats.columns = ["variable", "moyenne", "minimum", "maximum"]
            st.dataframe(stats, hide_index=True, use_container_width=True)
            st.caption("Cinq premieres lignes")
            st.dataframe(pd.DataFrame(apercu["sample"]), hide_index=True)

# ---------------------------------------------------------------------------
# Onglet Supervision (TP7)
# ---------------------------------------------------------------------------
with onglet_supervision:
    st.subheader("Sante, metriques et derive")
    try:
        sante = _get(api_url, "/health").json()
        stats_api = _get(api_url, "/stats").json()
    except requests.RequestException as erreur:
        st.error(f"API injoignable : {erreur}")
    else:
        col1, col2, col3 = st.columns(3)
        col1.metric("Modele charge", "oui" if sante["model_loaded"] else "non")
        col2.metric("Requetes", stats_api["requests"])
        col3.metric(
            "Latence moyenne", f"{stats_api['mean_latency_ms']:.1f} ms"
        )
        st.caption(
            f"Version {sante['version']} · erreurs 5xx : {stats_api['errors']} · "
            f"codes : {stats_api['by_status']}"
        )

    try:
        modele = _get(api_url, "/model")
        if modele.status_code == 200:
            infos = modele.json()
            st.write(
                f"Seuil {infos['threshold']:.2f} · entraine le {infos['trained_at']} · "
                f"F2 {infos['metrics'].get('f2', 0):.3f} · "
                f"rappel {infos['metrics'].get('recall', 0):.3f}"
            )
            with st.expander("Metadonnees du modele"):
                st.json(infos)
        derive = _get(api_url, "/drift", params={"last": 100})
        if derive.status_code == 200:
            rapport = derive.json()
            if not rapport["suffisant"]:
                st.info(
                    f"{rapport['n_releves']} releves recenses : il en faut au moins "
                    "30 pour juger la derive."
                )
            else:
                etat = "DERIVE" if rapport["derive"] else "pas de derive"
                st.write(f"Derive (seuil {rapport['limit']}) : {etat}")
                tableau = pd.DataFrame(rapport["features"]).T.reset_index()
                tableau.columns = ["variable", "ecart", "derive"]
                st.dataframe(tableau, hide_index=True, use_container_width=True)
        elif derive.status_code != 503:
            st.info(derive.text)
    except requests.RequestException as erreur:
        st.error(f"API injoignable : {erreur}")

    st.divider()
    st.subheader("Administration du corpus (role admin)")
    if not admin_key:
        st.caption(
            "Renseignez la cle admin dans la barre laterale pour reconstruire "
            "l'index (TF-IDF + embeddings Ollama) apres une modification des fiches."
        )
    elif st.button("Reindexer les fiches"):
        try:
            rep_reindex = _post(api_url, "/assistant/reindex", {}, admin_key, timeout=300)
        except requests.RequestException as erreur:
            st.error(f"API injoignable : {erreur}")
        else:
            if rep_reindex.status_code != 200:
                _afficher_erreur(rep_reindex)
            else:
                contenu = rep_reindex.json()
                st.success(f"{contenu['passages']} passages reindexes.")
                if contenu.get("index_semantique"):
                    st.write(
                        f"Index semantique : {contenu['morceaux_semantiques']} morceaux."
                    )
                else:
                    st.warning(
                        "Index semantique non reconstruit (Ollama indisponible ?) : "
                        "la recherche TF-IDF reste active."
                    )
                for retiree in contenu.get("phrases_retirees", []):
                    st.caption(
                        f"Phrase retiree de {retiree['document']} : {retiree['phrase']}"
                    )
                if contenu.get("erreur"):
                    st.caption(f"Detail : {contenu['erreur']}")
