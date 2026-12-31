"""Console de maintenance PrediMaint (Streamlit).

L'interface ne charge ni modele ni index : elle appelle l'API par HTTP. C'est
volontaire — une seule source de verite pour le scoring et l'assistant, et
l'interface peut tourner sur un autre poste que l'API. Les appels passent par
le client Python `predimaint.client` (TP3) : URL, cle `X-API-Key`, delais et
erreurs HTTP sont centralises au lieu d'etre repetes dans chaque onglet.

Quatre onglets :
- Prediction : releve de capteurs, score, facteurs, mode probable, assistant ;
- Incident : message libre -> incident structure par le LLM local (TP8) ;
- Donnees : apercu du jeu AI4I (TP3) ;
- Supervision : /health, /model, /stats et derive des entrees (TP7).
"""

from __future__ import annotations

import html
import os

import pandas as pd
import streamlit as st

from predimaint.client import PrediMaintClient, PrediMaintError

API_URL = os.getenv("PREDIMAINT_API_URL", "http://localhost:8000")
API_KEY = os.getenv("PREDIMAINT_API_KEY", "")
ADMIN_KEY = os.getenv("PREDIMAINT_ADMIN_KEY", "")
WEB_URL = os.getenv("PREDIMAINT_WEB_URL", "http://localhost:5500")

NIVEAUX = {
    "low": {
        "libelle": "Risque faible",
        "symbole": "●",
        "classe": "faible",
        "style": "success",
        "lecture": (
            "Ce relevé reste dans la zone normale : aucune action particulière "
            "n'est nécessaire pour ce cycle."
        ),
    },
    "medium": {
        "libelle": "Risque modéré",
        "symbole": "◆",
        "classe": "moyen",
        "style": "warning",
        "lecture": (
            "Risque intermédiaire : ce relevé mérite un coup d'œil sans arrêt "
            "automatique. Surveillez l'évolution des capteurs au prochain cycle."
        ),
    },
    "high": {
        "libelle": "Risque élevé",
        "symbole": "▲",
        "classe": "eleve",
        "style": "error",
        "lecture": (
            "Le modèle estime que ce cycle ressemble à ceux qui ont fini en panne. "
            "Vérifiez les points ci-dessous, puis confirmez — ou non — l'arrêt "
            "préventif avec le responsable de maintenance."
        ),
    },
}

FACTEURS_FR = {
    "air_temperature_k": "Température de l'air",
    "process_temperature_k": "Température du process",
    "rotational_speed_rpm": "Vitesse de rotation",
    "torque_nm": "Couple",
    "tool_wear_min": "Usure de l'outil",
    "temp_diff_k": "Écart de température",
    "power_w": "Puissance",
    "wear_torque": "Usure × couple",
    "type_M": "Produit type M",
    "type_H": "Produit type H",
}

MODES_FR = {
    "TWF": "usure de l'outil",
    "HDF": "dissipation thermique insuffisante",
    "PWF": "puissance hors plage",
    "OSF": "surcharge mécanique",
    "RNF": "panne aléatoire",
}

VARIABLES_FR = {
    "air_temperature_k": "Température de l'air (K)",
    "process_temperature_k": "Température du process (K)",
    "rotational_speed_rpm": "Vitesse de rotation (tr/min)",
    "torque_nm": "Couple (N·m)",
    "tool_wear_min": "Usure de l'outil (min)",
}

STYLE = """
<style>
:root {
  --papier: #f4eee2;
  --papier-2: #ebe3d2;
  --carte: #fffdf8;
  --encre: #14263a;
  --encre-douce: #4a5a6b;
  --bord: #d9cfbb;
  --orange: #d9480f;
  --orange-clair: #fbe4d8;
  --vert: #246b4e;
  --vert-clair: #e2f0e8;
  --jaune: #9a6700;
  --jaune-clair: #fbf0d5;
  --rouge: #b23a2f;
  --rouge-clair: #fbe3df;
  --serif: "Iowan Old Style", "Palatino Linotype", Palatino, Georgia, serif;
  --sans: "Aptos", "Segoe UI", system-ui, -apple-system, sans-serif;
  --mono: "Cascadia Mono", Consolas, "Courier New", monospace;
}

/* --- Fond et typographie generale ------------------------------------- */
[data-testid="stAppViewContainer"] {
  background-color: var(--papier);
  background-image:
    radial-gradient(circle at 12% 8%, rgba(217, 72, 15, .07), transparent 32%),
    radial-gradient(circle at 88% 0%, rgba(31, 110, 140, .08), transparent 28%),
    radial-gradient(rgba(20, 38, 58, .055) 1px, transparent 1px);
  background-size: auto, auto, 22px 22px;
  color: var(--encre);
  font-family: var(--sans);
}
[data-testid="stHeader"] { background: transparent; }
[data-testid="stMainBlockContainer"] {
  max-width: 1120px;
  padding: 1.2rem 1.2rem 2.5rem;
}
h1, h2, h3 {
  font-family: var(--serif) !important;
  color: var(--encre);
  letter-spacing: -.01em;
}
[data-testid="stMarkdownContainer"] p { color: var(--encre); }

/* --- En-tete (hero) --------------------------------------------------- */
.pm-hero {
  text-align: center;
  padding: 20px 22px 18px;
  margin-bottom: 14px;
  border: 1px solid var(--bord);
  border-top: 5px solid var(--orange);
  border-radius: 14px;
  background: linear-gradient(180deg, #fffdf8 0%, #f8f2e6 100%);
  box-shadow: 0 10px 26px rgba(20, 38, 58, .07);
}
.pm-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: .72rem;
  font-weight: 700;
  letter-spacing: .16em;
  text-transform: uppercase;
  color: var(--orange);
}
.pm-eyebrow svg { width: 16px; height: 16px; }
.pm-hero h1 {
  font-family: var(--serif) !important;
  font-weight: 700;
  font-size: clamp(2.1rem, 4.6vw, 3rem);
  margin: 6px 0 4px;
  line-height: 1.05;
  color: var(--encre);
}
.pm-hero .pm-baseline {
  max-width: 640px;
  margin: 0 auto;
  font-size: 1.04rem;
  color: var(--encre-douce);
  text-align: center;
}
.pm-hero .pm-baseline em { color: var(--encre); font-style: italic; }
.pm-chips {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
  margin-top: 14px;
}
.pm-chip {
  font-size: .78rem;
  padding: 5px 12px;
  border-radius: 999px;
  border: 1px solid var(--bord);
  background: #fff;
  color: var(--encre-douce);
}
.pm-chip b { color: var(--encre); }

/* --- Bandeau des 3 etapes --------------------------------------------- */
.pm-etapes {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
  margin: 4px 0 20px;
}
.pm-etape {
  text-align: center;
  padding: 12px 14px;
  background: var(--carte);
  border: 1px solid var(--bord);
  border-radius: 12px;
}
.pm-etape h3 { font-family: var(--serif) !important; }
.pm-etape .pm-num {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: var(--encre);
  color: #fdf8ee;
  font-family: var(--mono);
  font-size: .82rem;
  font-weight: 700;
}
.pm-etape h3 {
  margin: 8px 0 4px;
  font-size: 1.05rem;
}
.pm-etape p {
  margin: 0;
  font-size: .86rem;
  color: var(--encre-douce);
}
@media (max-width: 720px) {
  .pm-etapes { grid-template-columns: 1fr; }
}

/* --- Barre laterale --------------------------------------------------- */
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #13283d 0%, #0d1c2b 100%);
  border-right: 3px solid var(--orange);
  width: 300px !important;
  min-width: 300px !important;
}
[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3,
[data-testid="stSidebar"] p,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] .stMarkdown {
  color: #f1e9da;
}
[data-testid="stSidebar"] h2 { font-size: 1.25rem; }
[data-testid="stSidebar"] .pm-side-titre {
  text-align: center;
  padding: 4px 0 2px;
}
[data-testid="stSidebar"] .pm-side-titre strong {
  display: block;
  font-family: var(--serif);
  font-size: 1.45rem;
  color: #fdf8ee;
  letter-spacing: .01em;
}
[data-testid="stSidebar"] .pm-side-titre span {
  font-size: .72rem;
  letter-spacing: .14em;
  text-transform: uppercase;
  color: #e9a178;
}
[data-testid="stSidebar"] div[data-baseweb="input"],
[data-testid="stSidebar"] div[data-baseweb="base-input"] {
  background: #f8f3e8 !important;
  border-radius: 8px;
}
[data-testid="stSidebar"] input {
  color: var(--encre) !important;
  -webkit-text-fill-color: var(--encre) !important;
}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p,
[data-testid="stSidebar"] .stCaption {
  color: #c8d2dd;
}
[data-testid="stSidebar"] button[kind="secondary"],
[data-testid="stSidebar"] .stButton button {
  width: 100%;
  background: transparent;
  color: #fdf8ee;
  border: 1px solid rgba(253, 248, 238, .45);
  font-size: .8rem;
}
[data-testid="stSidebar"] .stButton button:hover {
  border-color: #f08c4b;
  color: #ffd9bf;
  background: rgba(217, 72, 15, .18);
}
.pm-side-note {
  margin-top: 8px;
  padding: 12px 13px;
  border-radius: 10px;
  background: rgba(255, 255, 255, .06);
  border: 1px solid rgba(255, 255, 255, .12);
  font-size: .8rem;
  line-height: 1.45;
  color: #dbe3ea;
}
.pm-side-note strong { color: #fdf8ee; }
.pm-side-note p { margin: 0 0 7px; color: #dbe3ea; }
.pm-side-note p:last-child { margin-bottom: 0; }
.pm-side-note a { color: #f6a877; text-decoration: none; font-weight: 600; }
.pm-side-note a:hover { text-decoration: underline; }
.pm-side-cles {
  margin-top: 8px;
  padding: 11px 13px;
  border-left: 3px solid var(--orange);
  border-radius: 0 8px 8px 0;
  background: rgba(217, 72, 15, .14);
  font-size: .78rem;
  line-height: 1.5;
  color: #f4e9db;
}
.pm-side-cles b { color: #ffd9bf; }
.pm-side-cles code {
  font-family: var(--mono);
  font-size: .74rem;
  color: #fff4e8;
  background: rgba(0, 0, 0, .25);
  padding: 1px 5px;
  border-radius: 4px;
}

/* --- Onglets ---------------------------------------------------------- */
.stTabs [data-baseweb="tab-list"] {
  justify-content: center;
  gap: 6px;
  border-bottom: 1px solid var(--bord);
  padding-bottom: 0;
}
.stTabs [data-baseweb="tab"] {
  height: auto;
  padding: 9px 18px;
  border-radius: 10px 10px 0 0;
  font-weight: 600;
  color: var(--encre-douce);
}
.stTabs [data-baseweb="tab"] p { font-size: .95rem; }
.stTabs [aria-selected="true"] {
  background: var(--carte);
  color: var(--orange) !important;
  border: 1px solid var(--bord);
  border-bottom: 2px solid var(--carte);
}
.stTabs [aria-selected="true"] p { color: var(--orange) !important; }
.stTabs [data-baseweb="tab-highlight"] { background: var(--orange); }
.stTabs [data-baseweb="tab-border"] { background: var(--bord); }

/* --- Titres de section centres --------------------------------------- */
.pm-section {
  text-align: center;
  margin: 18px auto 10px;
  max-width: 720px;
}
.pm-section .pm-kicker {
  font-size: .7rem;
  font-weight: 700;
  letter-spacing: .16em;
  text-transform: uppercase;
  color: var(--orange);
}
.pm-section h2 {
  font-family: var(--serif) !important;
  margin: 4px 0 4px;
  font-size: 1.65rem;
  padding: 0;
}
.pm-section p {
  margin: 0;
  color: var(--encre-douce);
  font-size: .93rem;
}

/* --- Formulaires et cartes ------------------------------------------- */
[data-testid="stForm"] {
  background: var(--carte);
  border: 1px solid var(--bord);
  border-radius: 14px;
  padding: 18px 20px 14px;
  box-shadow: 0 6px 18px rgba(20, 38, 58, .05);
}
[data-testid="stForm"] [data-testid="stFormSubmitButton"] button,
.stButton button[kind="primary"],
.stButton button {
  background: var(--encre);
  color: #fdf8ee;
  border: 1px solid var(--encre);
  border-radius: 8px;
  padding: 8px 20px;
  font-weight: 600;
  letter-spacing: .02em;
  box-shadow: none;
}
[data-testid="stForm"] [data-testid="stFormSubmitButton"] button:hover,
.stButton button:hover {
  background: var(--orange);
  border-color: var(--orange);
  color: #fff;
}
[data-testid="stFormSubmitButton"] { text-align: center; }
[data-testid="stFormSubmitButton"] button { min-width: 240px; }
[data-testid="stTextInputRootElement"],
[data-testid="stNumberInputContainer"] {
  background: #fffdf8;
}
label p { font-weight: 600; color: var(--encre); }

/* --- Metriques -------------------------------------------------------- */
[data-testid="stMetric"] {
  background: var(--carte);
  border: 1px solid var(--bord);
  border-top: 3px solid var(--orange);
  border-radius: 12px;
  padding: 14px 12px 10px;
  text-align: center;
}
[data-testid="stMetricLabel"] { justify-content: center; }
[data-testid="stMetricLabel"] p {
  font-size: .76rem;
  letter-spacing: .06em;
  text-transform: uppercase;
  color: var(--encre-douce);
  text-align: center;
}
[data-testid="stMetricValue"] {
  justify-content: center;
  font-family: var(--serif);
  color: var(--encre);
}
[data-testid="stMetricValue"] > div { justify-content: center; }

/* --- Cartes de resultat ---------------------------------------------- */
.pm-resultat {
  margin: 16px 0 6px;
  padding: 20px 22px 18px;
  border-radius: 14px;
  border: 1px solid var(--bord);
  background: var(--carte);
  text-align: center;
  box-shadow: 0 8px 22px rgba(20, 38, 58, .07);
}
.pm-resultat.pm-eleve { border-top: 5px solid var(--rouge); }
.pm-resultat.pm-moyen { border-top: 5px solid #c08a1e; }
.pm-resultat.pm-faible { border-top: 5px solid var(--vert); }
.pm-badge {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 4px 13px;
  border-radius: 999px;
  font-size: .78rem;
  font-weight: 700;
  letter-spacing: .07em;
  text-transform: uppercase;
}
.pm-eleve .pm-badge { background: var(--rouge-clair); color: var(--rouge); }
.pm-moyen .pm-badge { background: var(--jaune-clair); color: var(--jaune); }
.pm-faible .pm-badge { background: var(--vert-clair); color: var(--vert); }
.pm-score {
  display: flex;
  flex-direction: column;
  align-items: center;
  margin: 10px 0 12px;
}
.pm-score-valeur {
  font-family: var(--serif);
  font-size: clamp(2.8rem, 6vw, 4rem);
  line-height: 1;
  color: var(--encre);
}
.pm-score-label {
  margin-top: 4px;
  font-size: .8rem;
  letter-spacing: .1em;
  text-transform: uppercase;
  color: var(--encre-douce);
}
.pm-jauge {
  position: relative;
  height: 12px;
  max-width: 560px;
  margin: 20px auto 26px;
  border-radius: 999px;
  background: #e9e1d0;
}
.pm-jauge-remplie {
  height: 100%;
  border-radius: 999px;
  background: var(--encre);
}
.pm-eleve .pm-jauge-remplie { background: var(--rouge); }
.pm-moyen .pm-jauge-remplie { background: #c08a1e; }
.pm-faible .pm-jauge-remplie { background: var(--vert); }
.pm-jauge-seuil {
  position: absolute;
  top: -6px;
  width: 2px;
  height: 24px;
  background: var(--encre);
}
.pm-jauge-seuil span {
  position: absolute;
  top: 25px;
  left: 50%;
  transform: translateX(-50%);
  white-space: nowrap;
  font-family: var(--mono);
  font-size: .7rem;
  color: var(--encre-douce);
}
.pm-lecture {
  max-width: 620px;
  margin: 0 auto;
  font-size: .95rem;
  line-height: 1.5;
  color: var(--encre);
  text-align: center;
}
.pm-verdict {
  display: block;
  margin-top: 8px;
  font-family: var(--serif);
  font-size: 1.2rem;
  color: var(--encre);
}

/* --- Encadres, expanders, tableaux ----------------------------------- */
[data-testid="stAlert"] { border-radius: 10px; }
[data-testid="stExpander"] details {
  background: var(--carte);
  border: 1px solid var(--bord);
  border-radius: 10px;
}
[data-testid="stDataFrame"] { border: 1px solid var(--bord); border-radius: 10px; }
.pm-note-centre {
  text-align: center;
  color: var(--encre-douce);
  font-size: .84rem;
  margin-top: 6px;
}
.pm-source {
  text-align: center;
  font-size: .8rem;
  color: var(--encre-douce);
}
.pm-pied {
  text-align: center;
  margin-top: 26px;
  padding-top: 14px;
  border-top: 1px dashed var(--bord);
  font-size: .78rem;
  color: var(--encre-douce);
  letter-spacing: .03em;
}
.pm-pied b { color: var(--encre); }
</style>
"""

ICONE = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M3 12h4l2.2-6 4 12 2.3-6H21"/></svg>'
)


@st.cache_resource(max_entries=4)
def _client(api_url: str, api_key: str, admin_key: str) -> PrediMaintClient:
    """Un client par combinaison URL/cles, reutilise entre les reruns Streamlit."""
    return PrediMaintClient(api_url, api_key=api_key, admin_key=admin_key)


def _afficher_erreur(erreur: PrediMaintError) -> None:
    """Affiche le code HTTP et le detail renvoyes par l'API (ou le reseau)."""
    if erreur.status_code:
        st.error(f"Erreur {erreur.status_code} : {erreur.detail}")
    else:
        st.error(erreur.detail)


def _section(kicker: str, titre: str, sous_titre: str = "") -> None:
    """Titre de section centre, avec un sur-titre en petites capitales."""
    sous = f"<p>{html.escape(sous_titre)}</p>" if sous_titre else ""
    st.markdown(
        f'<div class="pm-section"><div class="pm-kicker">{html.escape(kicker)}'
        f"</div><h2>{html.escape(titre)}</h2>{sous}</div>",
        unsafe_allow_html=True,
    )


def _hero() -> None:
    """En-tete editorial : promesse claire, trois reperes, ton non technique."""
    st.markdown(
        f"""
        <div class="pm-hero">
          <div class="pm-eyebrow">{ICONE} Maintenance prédictive · aide à la décision</div>
          <h1>PrediMaint</h1>
          <p class="pm-baseline">Anticiper la panne d'une machine à partir de ses
          capteurs, <em>sans jamais décider à votre place.</em></p>
          <div class="pm-chips">
            <span class="pm-chip"><b>1</b> relevé de capteurs</span>
            <span class="pm-chip"><b>1</b> score de risque</span>
            <span class="pm-chip"><b>1</b> décision humaine</span>
          </div>
        </div>
        <div class="pm-etapes">
          <div class="pm-etape"><span class="pm-num">01</span>
            <h3>Relever</h3>
            <p>Capteurs du cycle en cours : températures, vitesse, couple,
            usure.</p></div>
          <div class="pm-etape"><span class="pm-num">02</span>
            <h3>Comparer</h3>
            <p>Le relevé est confronté à 8 000 cycles déjà observés.</p></div>
          <div class="pm-etape"><span class="pm-num">03</span>
            <h3>Décider</h3>
            <p>Au-dessus du seuil, le responsable valide l'intervention.</p></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _resultat_html(resultat: dict) -> str:
    """Carte de resultat lisible : badge, score, jauge et phrase d'explication."""
    niveau = NIVEAUX[resultat["alert_level"]]
    proba = float(resultat["failure_probability"])
    seuil = float(resultat["threshold"])
    pourcent = max(0.0, min(100.0, proba * 100.0))
    position = max(0.0, min(100.0, seuil * 100.0))
    verdict = "Panne probable sur ce cycle" if resultat["prediction"] else (
        "Pas de panne attendue sur ce cycle"
    )
    return f"""
    <div class="pm-resultat pm-{niveau['classe']}">
      <span class="pm-badge">{niveau['symbole']} {niveau['libelle']}</span>
      <span class="pm-verdict">{verdict}</span>
      <div class="pm-score">
        <span class="pm-score-valeur">{proba:.1%}</span>
        <span class="pm-score-label">probabilité de panne estimée</span>
      </div>
      <div class="pm-jauge" title="Score comparé au seuil de décision">
        <div class="pm-jauge-remplie" style="width:{pourcent:.1f}%"></div>
        <div class="pm-jauge-seuil" style="left:{position:.1f}%">
          <span>seuil {seuil:.0%}</span>
        </div>
      </div>
      <p class="pm-lecture">{niveau['lecture']}</p>
    </div>
    """


st.set_page_config(
    page_title="PrediMaint · console de maintenance",
    page_icon=":material/precision_manufacturing:",
    layout="wide",
)
st.markdown(STYLE, unsafe_allow_html=True)

with st.sidebar:
    st.markdown(
        '<div class="pm-side-titre"><span>Console de maintenance</span>'
        "<strong>PrediMaint</strong></div>",
        unsafe_allow_html=True,
    )
    st.markdown("### Connexion")
    api_url = st.text_input("URL de l'API", value=API_URL)
    api_key = st.text_input(
        "Clé technicien",
        value=API_KEY,
        type="password",
        placeholder="Démo : changez-moi",
        help="Autorise la prédiction et l'assistant sur les fiches publiques.",
    )
    admin_key = st.text_input(
        "Clé administrateur",
        value=ADMIN_KEY,
        type="password",
        placeholder="Démo : changez-moi-admin",
        help="En plus : tarifs des pièces et réindexation du corpus.",
    )
    api = _client(api_url, api_key, admin_key)

    if st.button("Tester la connexion"):
        try:
            sante = api.health()
        except PrediMaintError as erreur:
            _afficher_erreur(erreur)
        else:
            etat = "modèle chargé" if sante.get("model_loaded") else "modèle absent"
            st.success(f"API joignable · {etat} · version {sante.get('version', '?')}")

    st.markdown(
        '<div class="pm-side-cles">'
        "<b>Clé technicien</b> — prédire et interroger les fiches publiques."
        "<br><b>Clé administrateur</b> — en plus : tarifs et réindexation."
        "<br>Démo : <code>changez-moi</code> et <code>changez-moi-admin</code>."
        "</div>",
        unsafe_allow_html=True,
    )

    st.markdown("### Deux interfaces, un même moteur")
    st.markdown(
        '<div class="pm-side-note">'
        "<p><strong>Cette console</strong> — le poste complet : prédiction, "
        "assistant documentaire, incident, données et supervision.</p>"
        "<p><strong>Le poste de quart</strong> — un client web léger pour aller "
        "à l'essentiel : prédire et interroger les fiches. "
        f'<a href="{html.escape(WEB_URL)}" target="_blank">Ouvrir le poste de quart</a></p>'
        "<p>Les deux parlent à la même API : une seule logique de score, "
        "un seul assistant.</p>"
        f'<p><a href="{html.escape(api_url.rstrip("/"))}/docs" target="_blank">'
        "Documentation technique de l'API</a></p>"
        "</div>",
        unsafe_allow_html=True,
    )
    st.caption(
        "Ollama est optionnel : sans LLM local, l'assistant renvoie l'extrait "
        "de fiche le plus proche (recherche TF-IDF hors ligne)."
    )

_hero()

onglet_prediction, onglet_incident, onglet_donnees, onglet_supervision = st.tabs(
    [
        ":material/sensors: Prédiction",
        ":material/assignment: Incident",
        ":material/database: Données",
        ":material/monitor_heart: Supervision",
    ]
)

# ---------------------------------------------------------------------------
# Onglet Prediction
# ---------------------------------------------------------------------------
with onglet_prediction:
    _section(
        "Étape 1 · le relevé",
        "Relevé de la machine",
        "Recopiez les mesures affichées par la machine. Les valeurs proposées "
        "correspondent à un cycle normal.",
    )
    with st.form("releve"):
        col1, col2, col3 = st.columns(3)
        product_type = col1.selectbox(
            "Type de produit",
            ["L", "M", "H"],
            index=1,
            help="Gamme fabriquée : L (légère), M (moyenne) ou H (haute).",
        )
        air = col2.number_input(
            "Température de l'air (K)",
            value=298.1,
            step=0.1,
            format="%.1f",
            help="Température ambiante autour de la machine, en kelvins.",
        )
        process = col3.number_input(
            "Température du process (K)",
            value=308.6,
            step=0.1,
            format="%.1f",
            help="Température du cycle de fabrication, en kelvins.",
        )
        rpm = col1.number_input(
            "Vitesse de rotation (tr/min)",
            value=1551.0,
            step=10.0,
            format="%.0f",
            help="Vitesse de la broche ; une chute peut trahir une surcharge.",
        )
        torque = col2.number_input(
            "Couple (N·m)",
            value=42.8,
            step=1.0,
            format="%.1f",
            help="Effort de coupe mesuré sur l'outil, en newtons-mètres.",
        )
        wear = col3.number_input(
            "Usure de l'outil (min)",
            value=0.0,
            step=1.0,
            format="%.0f",
            help="Temps d'utilisation cumulé de l'outil, en minutes.",
        )
        envoye = st.form_submit_button("Évaluer le risque de panne")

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
            st.session_state["prediction"] = api.predict(charge)
            st.session_state["dernier_releve"] = charge
        except PrediMaintError as erreur:
            _afficher_erreur(erreur)

    resultat = st.session_state.get("prediction")
    if resultat:
        st.markdown(_resultat_html(resultat), unsafe_allow_html=True)

        mode = resultat.get("likely_mode")
        if mode:
            nom_mode = MODES_FR.get(mode, mode)
            st.info(
                f"**Piste de panne : {nom_mode} ({mode}).** D'après les seuils "
                "du constructeur, ce n'est pas une certitude du modèle : c'est "
                "un point de départ pour consulter la fiche de maintenance."
            )

        _section(
            "Étape 2 · comprendre",
            "Ce qui pèse le plus dans ce relevé",
            "Le poids combine l'importance habituelle de la variable et son "
            "écart par rapport à la normale. C'est une piste, pas une cause.",
        )
        facteurs = pd.DataFrame(resultat["top_factors"])
        if not facteurs.empty:
            facteurs["facteur"] = facteurs["feature"].map(
                lambda nom: FACTEURS_FR.get(nom, nom)
            )
            facteurs = facteurs.rename(
                columns={"value": "valeur", "contribution": "poids"}
            )
            st.bar_chart(
                facteurs.set_index("facteur")["poids"],
                horizontal=True,
                color="#d9480f",
                height=220,
            )
            st.dataframe(
                facteurs[["facteur", "valeur", "poids"]],
                hide_index=True,
                width="stretch",
            )
        else:
            st.info("Aucune variable ne sort nettement de l'ordinaire.")

        releve = st.session_state.get("dernier_releve")
        with st.expander("Détails techniques — score, contributions et seuil"):
            st.caption(
                "Réponse brute de POST /predict. La valeur « poids » ci-dessus "
                "est une approximation heuristique ; /explain fournit la "
                "contribution détaillée de chaque variable."
            )
            st.json(resultat)
            if releve:
                try:
                    explication = api.explain(releve)
                except PrediMaintError as erreur:
                    _afficher_erreur(erreur)
                else:
                    botte = pd.DataFrame(explication["contributions"])
                    botte["facteur"] = botte["feature"].map(
                        lambda nom: FACTEURS_FR.get(nom, nom)
                    )
                    botte = botte.rename(columns={"value": "valeur"})
                    st.dataframe(
                        botte[["facteur", "valeur", "contribution"]],
                        hide_index=True,
                        width="stretch",
                    )
                    st.caption(
                        f"Seuil {explication['threshold']:.0%} · probabilité "
                        f"{explication['failure_probability']:.1%} · "
                        f"méthode : {explication['method']}"
                    )
                    st.json(explication)

        st.markdown(
            f'<p class="pm-note-centre">Version du modèle : '
            f'{html.escape(str(resultat["model_version"]))}</p>',
            unsafe_allow_html=True,
        )

        # --- Assistant documentaire ---------------------------------------
        _section(
            "Étape 3 · agir",
            "Que faire maintenant ?",
            "Interrogez les fiches de maintenance : symptômes, procédure, "
            "pièces. Les réponses citent toujours leurs sources.",
        )
        question = st.text_input(
            "Votre question (symptôme, mode de panne, procédure)",
            value=(
                f"Symptômes et procédure pour le mode {mode} ?" if mode else ""
            ),
            key="question_assistant",
        )
        use_llm = st.checkbox(
            "Rédiger la réponse avec le LLM local (Ollama) si disponible",
            value=True,
            key="use_llm_assistant",
            help="Décoché, ou sans Ollama, l'assistant renvoie l'extrait de "
            "fiche le plus pertinent, sans réseau.",
        )
        if st.button("Chercher dans les fiches") and question.strip():
            try:
                contenu = api.assistant(
                    question,
                    failure_mode=mode,
                    use_llm=use_llm,
                    timeout=300,
                )
            except PrediMaintError as erreur:
                _afficher_erreur(erreur)
            else:
                if contenu.get("refused"):
                    st.warning(contenu["answer"])
                else:
                    st.success(contenu["answer"])
                for source in contenu["sources"]:
                    st.markdown(
                        f'<p class="pm-source">Source : '
                        f'{html.escape(str(source["document"]))} › '
                        f'{html.escape(str(source["section"]))} '
                        f'(pertinence {source["score"]}, accès '
                        f'{html.escape(str(source.get("acces", "tous")))})</p>',
                        unsafe_allow_html=True,
                    )
                recherche = (
                    "index sémantique"
                    if contenu.get("retrieval") == "semantique"
                    else "TF-IDF hors ligne"
                )
                redigee = "oui" if contenu.get("generated") else "non"
                st.markdown(
                    f'<p class="pm-note-centre">Rôle : '
                    f'{html.escape(str(contenu.get("role")))} · recherche : '
                    f"{recherche} · rédigée par LLM : {redigee}</p>",
                    unsafe_allow_html=True,
                )

# ---------------------------------------------------------------------------
# Onglet Incident (LLM local, TP8)
# ---------------------------------------------------------------------------
with onglet_incident:
    _section(
        "Formulaire guidé",
        "Transformer un message en incident structuré",
        "Un technicien raconte ce qu'il constate ; le LLM local en extrait la "
        "machine, le symptôme, l'urgence et la température, dans un cadre vérifié.",
    )
    message = st.text_area(
        "Message du technicien",
        value="La presse 3 chauffe, 85 °C, et vibre fort depuis ce matin.",
        key="message_incident",
    )
    if st.button("Extraire l'incident"):
        try:
            st.json(api.incident(message, timeout=300))
        except PrediMaintError as erreur:
            if erreur.status_code == 503:
                st.info(
                    "L'extraction d'incident a besoin du LLM local (Ollama), "
                    "qui n'est pas actif pour le moment. Tout le reste de la "
                    "console fonctionne sans lui."
                )
            else:
                _afficher_erreur(erreur)
    st.caption(
        "Sans clé technicien valide, l'API répond 401 ; avec Ollama éteint, "
        "elle répond 503. Le formulaire imposé par schéma JSON empêche les "
        "réponses fantaisistes."
    )

# ---------------------------------------------------------------------------
# Onglet Donnees (TP3)
# ---------------------------------------------------------------------------
with onglet_donnees:
    _section(
        "Matière première",
        "Le jeu de données AI4I 2020",
        "10 000 cycles machine réels issus du dépôt public UCI (CC BY 4.0), "
        "utilisés pour entraîner et évaluer le modèle.",
    )
    try:
        apercu = api.dataset_summary()
    except PrediMaintError as erreur:
        if erreur.status_code == 503:
            st.info(erreur.detail)
        else:
            _afficher_erreur(erreur)
    else:
        col1, col2, col3 = st.columns(3)
        col1.metric("Cycles observés", f"{apercu['rows']:,}".replace(",", " "))
        col2.metric("Taux de pannes", f"{apercu['failure_rate']:.2%}")
        col3.metric("Variables mesurées", len(apercu.get("numeric", {})))
        stats = pd.DataFrame(apercu["numeric"]).T.reset_index()
        stats["variable"] = stats["index"].map(
            lambda nom: VARIABLES_FR.get(nom, nom)
        )
        stats = stats.rename(
            columns={
                "mean": "moyenne",
                "min": "minimum",
                "max": "maximum",
            }
        )[["variable", "moyenne", "minimum", "maximum"]]
        st.dataframe(stats, hide_index=True, width="stretch")
        st.caption("Cinq premiers cycles du fichier")
        echantillon = pd.DataFrame(apercu["sample"])
        echantillon = echantillon.rename(
            columns={
                "udi": "n°",
                "product_id": "identifiant",
                "product_type": "type",
                "air_temperature_k": "T. air (K)",
                "process_temperature_k": "T. process (K)",
                "rotational_speed_rpm": "vitesse (tr/min)",
                "torque_nm": "couple (N·m)",
                "tool_wear_min": "usure (min)",
                "machine_failure": "panne",
            }
        )
        st.dataframe(echantillon, hide_index=True, width="stretch")

# ---------------------------------------------------------------------------
# Onglet Supervision (TP7)
# ---------------------------------------------------------------------------
with onglet_supervision:
    _section(
        "Cockpit",
        "Santé du service et dérive des données",
        "Garder un œil sur l'API, la qualité du modèle et l'écart entre les "
        "relevés reçus et ceux de l'entraînement.",
    )
    try:
        sante = api.health()
        stats_api = api.stats()
    except PrediMaintError as erreur:
        _afficher_erreur(erreur)
    else:
        col1, col2, col3 = st.columns(3)
        col1.metric("Modèle chargé", "oui" if sante["model_loaded"] else "non")
        col2.metric("Requêtes servies", stats_api["requests"])
        col3.metric(
            "Latence moyenne", f"{stats_api['mean_latency_ms']:.1f} ms"
        )
        st.markdown(
            f'<p class="pm-note-centre">Version {html.escape(str(sante["version"]))}'
            f" · erreurs serveur : {stats_api['errors']} · codes HTTP : "
            f"{html.escape(str(stats_api['by_status']))}</p>",
            unsafe_allow_html=True,
        )

    try:
        infos = api.model()
    except PrediMaintError as erreur:
        if erreur.status_code == 503:
            st.info(erreur.detail)
        else:
            _afficher_erreur(erreur)
    else:
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Seuil de décision", f"{infos['threshold']:.0%}")
        col2.metric("Rappel", f"{infos['metrics'].get('recall', 0):.3f}")
        col3.metric("F2 (score clé)", f"{infos['metrics'].get('f2', 0):.3f}")
        col4.metric(
            "Fausses alertes",
            f"{infos['metrics'].get('false_alarm_rate', 0):.2%}",
        )
        st.markdown(
            f'<p class="pm-note-centre">Entraîné le '
            f'{html.escape(str(infos["trained_at"]))} · calibration : '
            f'{html.escape(str(infos.get("calibration", "aucune")))}</p>',
            unsafe_allow_html=True,
        )
        with st.expander("Détails techniques — métadonnées du modèle"):
            st.json(infos)

    try:
        rapport = api.drift(last=100)
    except PrediMaintError as erreur:
        if erreur.status_code == 503:
            st.info(erreur.detail)
        else:
            _afficher_erreur(erreur)
    else:
        if not rapport["suffisant"]:
            st.info(
                f"{rapport['n_releves']} relevés recensés : il en faut au moins "
                "30 pour juger la dérive."
            )
        else:
            etat = "DÉRIVE DÉTECTÉE" if rapport["derive"] else "pas de dérive"
            st.write(f"Dérive (seuil {rapport['limit']}) : {etat}")
            tableau = pd.DataFrame(rapport["features"]).T.reset_index()
            tableau.columns = ["variable", "écart", "dérive"]
            tableau["variable"] = tableau["variable"].map(
                lambda nom: FACTEURS_FR.get(nom, VARIABLES_FR.get(nom, nom))
            )
            st.dataframe(tableau, hide_index=True, width="stretch")

    st.divider()
    _section(
        "Administration",
        "Reconstruire l'index documentaire",
        "Réservé au rôle administrateur : recharge les fiches et recalcule "
        "l'index de recherche après une modification.",
    )
    if not admin_key:
        st.info(
            "Renseignez la clé administrateur dans la barre latérale pour "
            "reconstruire l'index (TF-IDF + embeddings Ollama)."
        )
    elif st.button("Réindexer les fiches"):
        try:
            contenu = api.reindex(timeout=300)
        except PrediMaintError as erreur:
            _afficher_erreur(erreur)
        else:
            st.success(f"{contenu['passages']} passages réindexés.")
            if contenu.get("index_semantique"):
                st.write(
                    f"Index sémantique : {contenu['morceaux_semantiques']} morceaux."
                )
            else:
                st.warning(
                    "Index sémantique non reconstruit (Ollama indisponible ?) : "
                    "la recherche TF-IDF reste active."
                )
            for retiree in contenu.get("phrases_retirees", []):
                st.caption(
                    f"Phrase retirée de {retiree['document']} : {retiree['phrase']}"
                )
            if contenu.get("erreur"):
                st.caption(f"Détail : {contenu['erreur']}")

st.markdown(
    '<div class="pm-pied"><b>PrediMaint 1.0.0</b> · Projet académique · '
    "Aide à la décision : aucun arrêt n'est déclenché automatiquement.</div>",
    unsafe_allow_html=True,
)
