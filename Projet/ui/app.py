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
import re

import pandas as pd
import streamlit as st

from predimaint.client import PrediMaintClient, PrediMaintError

API_URL = os.getenv("PREDIMAINT_API_URL", "http://localhost:8000")
WEB_URL = os.getenv("PREDIMAINT_WEB_URL", "http://localhost:5500")
DEMO_TECH_KEY = "technician321"
DEMO_ADMIN_KEY = "admin321"

PLAGES_USUELLES = {
    "air_temperature_k": ("Température de l'air", 295.0, 305.0, " K", 1, 250.0, 350.0),
    "process_temperature_k": ("Température du process", 306.0, 314.0, " K", 1, 250.0, 400.0),
    "rotational_speed_rpm": (
        "Vitesse de rotation",
        1168.0,
        2886.0,
        " tr/min",
        0,
        0.0,
        10_000.0,
    ),
    "torque_nm": ("Couple", 3.8, 76.6, " N·m", 1, 0.0, 500.0),
    "tool_wear_min": ("Usure de l'outil", 0.0, 253.0, " min", 0, 0.0, 10_000.0),
}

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

/* --- Contraste des boutons ------------------------------------------- */
.stButton button,
[data-testid="stForm"] [data-testid="stFormSubmitButton"] button {
  color: #fdf8ee !important;
}
.stButton button p,
.stButton button span,
[data-testid="stForm"] [data-testid="stFormSubmitButton"] button p,
[data-testid="stForm"] [data-testid="stFormSubmitButton"] button span,
[data-testid="stForm"] [data-testid="stFormSubmitButton"] button div {
  color: #fdf8ee !important;
}
.stButton button[kind="primary"] p,
.stButton button[kind="primary"] span {
  color: #fffdf8 !important;
}
.stButton button[kind="primary"] {
  background: var(--orange) !important;
  border-color: var(--orange) !important;
  color: #fffdf8 !important;
}
.stButton button[kind="primary"]:hover {
  background: var(--orange-2, #b83a08) !important;
  border-color: var(--orange-2, #b83a08) !important;
}
[data-testid="stSidebar"] .stButton button[kind="primary"] {
  background: var(--orange) !important;
  border-color: var(--orange) !important;
  color: #fffdf8 !important;
  font-weight: 700;
}
[data-testid="stSidebar"] .stButton button[kind="primary"]:hover {
  background: #b83a08 !important;
  border-color: #b83a08 !important;
  color: #fffdf8 !important;
}
[data-testid="stSidebar"] .pm-side-statut {
  margin-top: 8px;
  padding: 7px 10px;
  border-radius: 8px;
  font-size: .76rem;
  line-height: 1.4;
  background: rgba(255, 255, 255, .06);
  border: 1px solid rgba(255, 255, 255, .14);
  color: #dbe3ea;
}
[data-testid="stSidebar"] .pm-side-statut.en-ligne { border-left: 3px solid #4fc38b; }
[data-testid="stSidebar"] .pm-side-statut.hors-ligne { border-left: 3px solid #e27267; }
[data-testid="stSidebar"] .pm-side-role {
  margin-top: 8px;
  padding: 11px 12px;
  border-radius: 10px;
  font-size: .8rem;
  line-height: 1.45;
  background: rgba(255, 255, 255, .07);
  border: 1px solid rgba(255, 255, 255, .16);
  color: #eef3f7;
}
[data-testid="stSidebar"] .pm-side-role.admin { border-left: 4px solid #f08c4b; }
[data-testid="stSidebar"] .pm-side-role.tech { border-left: 4px solid #4fc38b; }
[data-testid="stSidebar"] .pm-side-role b { color: #fffdf8; }
[data-testid="stSidebar"] .pm-side-role ul { margin: 5px 0 0; padding-left: 17px; }
[data-testid="stSidebar"] .pm-side-role li { margin: 2px 0; }
.pm-side-erreur {
  margin-top: 8px;
  padding: 8px 10px;
  border-radius: 8px;
  background: rgba(226, 114, 103, .2);
  border-left: 3px solid #e27267;
  font-size: .78rem;
  line-height: 1.4;
  color: #ffe1dc;
}

/* --- Page d'accueil avant connexion ---------------------------------- */
.pm-gate {
  text-align: center;
  max-width: 980px;
  margin: 4px auto 14px;
  padding: 24px 24px 20px;
  background: var(--carte);
  border: 1px solid var(--bord);
  border-top: 5px solid var(--orange);
  border-radius: 16px;
  box-shadow: 0 10px 26px rgba(20, 38, 58, .07);
}
.pm-gate .pm-cadenas {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background: var(--orange-clair);
  color: var(--orange);
}
.pm-gate .pm-cadenas svg { width: 26px; height: 26px; }
.pm-gate h2 {
  font-family: var(--serif) !important;
  font-size: 1.7rem;
  margin: 8px 0 4px;
}
.pm-gate p { color: var(--encre-douce); max-width: 660px; margin: 0 auto 8px; }
.pm-grille-2 {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 14px;
  margin-top: 16px;
  text-align: left;
}
.pm-grille-4 {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 10px;
  margin-top: 14px;
  text-align: left;
}
.pm-role {
  padding: 14px 16px;
  border-radius: 12px;
  border: 1px solid var(--bord);
  background: #fbf7ee;
}
.pm-role.tech { border-left: 4px solid var(--vert); background: var(--vert-clair); }
.pm-role.admin { border-left: 4px solid var(--orange); background: var(--orange-clair); }
.pm-role h3 { margin: 0 0 2px; font-size: 1.06rem; }
.pm-role .pm-role-tag {
  display: inline-block;
  font-size: .68rem;
  font-weight: 700;
  letter-spacing: .08em;
  text-transform: uppercase;
  padding: 2px 8px;
  border-radius: 999px;
  background: #fffdf8;
  border: 1px solid var(--bord);
  color: var(--encre);
  margin-bottom: 5px;
}
.pm-role ul { margin: 6px 0 0; padding-left: 18px; font-size: .86rem; color: var(--encre); }
.pm-role li { margin: 2px 0; }
.pm-role .pm-role-note { font-size: .78rem; color: var(--encre-douce); margin: 6px 0 0; }
.pm-feature {
  padding: 11px 10px;
  border-radius: 11px;
  border: 1px solid var(--bord);
  background: #fffdf8;
  text-align: center;
}
.pm-feature .pm-feature-sym { color: var(--orange); font-size: .95rem; }
.pm-feature b { display: block; font-family: var(--serif); font-size: .98rem; margin: 2px 0; }
.pm-feature span { font-size: .78rem; color: var(--encre-douce); line-height: 1.35; }
.pm-gate .pm-gate-keys {
  margin: 16px auto 0;
  max-width: 660px;
  padding: 10px 14px;
  border-radius: 10px;
  background: var(--orange-clair);
  border-left: 3px solid var(--orange);
  font-size: .82rem;
  color: var(--encre);
}
.pm-gate .pm-gate-keys code {
  font-family: var(--mono);
  background: rgba(20, 38, 58, .09);
  padding: 1px 5px;
  border-radius: 4px;
}

/* --- Bandeau de session et guide du score ---------------------------- */
.pm-session {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  align-items: center;
  gap: 6px 12px;
  margin: 0 auto 14px;
  padding: 8px 16px;
  max-width: 820px;
  border-radius: 999px;
  border: 1px solid var(--bord);
  background: rgba(255, 253, 248, .86);
  font-size: .82rem;
  color: var(--encre-douce);
}
.pm-session b { color: var(--encre); }
.pm-session .pm-role-tag {
  font-size: .68rem;
  font-weight: 700;
  letter-spacing: .08em;
  text-transform: uppercase;
  padding: 2px 9px;
  border-radius: 999px;
  background: var(--vert-clair);
  color: var(--vert);
}
.pm-session.admin .pm-role-tag { background: var(--orange-clair); color: var(--orange-2, #b83a08); }
.pm-guide {
  margin: 14px 0 6px;
  padding: 18px 20px 16px;
  border-radius: 14px;
  border: 1px solid var(--bord);
  background: var(--carte);
  text-align: center;
  box-shadow: 0 6px 18px rgba(20, 38, 58, .05);
}
.pm-guide h3 { font-family: var(--serif) !important; margin: 0 0 4px; font-size: 1.25rem; }
.pm-guide p { max-width: 660px; margin: 0 auto 6px; color: var(--encre-douce); font-size: .9rem; }
.pm-zone-bar {
  display: flex;
  height: 15px;
  max-width: 620px;
  margin: 14px auto 7px;
  border-radius: 999px;
  overflow: hidden;
}
.pm-zone-bar .z-verte { background: var(--vert); }
.pm-zone-bar .z-ambre { background: #c08a1e; }
.pm-zone-bar .z-rouge { background: var(--rouge); }
.pm-zone-legende {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 6px;
  margin-top: 4px;
}
.pm-zone-pill {
  font-size: .76rem;
  font-weight: 600;
  padding: 3px 10px;
  border-radius: 999px;
}
.pm-zone-pill.verte { background: var(--vert-clair); color: var(--vert); }
.pm-zone-pill.ambre { background: var(--jaune-clair); color: var(--jaune); }
.pm-zone-pill.rouge { background: var(--rouge-clair); color: var(--rouge); }

/* --- Reperes metier : cinq modes de panne ---------------------------- */
.pm-modes {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 10px;
  margin: 8px 0 16px;
}
.pm-mode {
  text-align: center;
  padding: 12px 10px 11px;
  border-radius: 12px;
  border: 1px solid var(--bord);
  background: var(--carte);
  box-shadow: 0 4px 12px rgba(20, 38, 58, .04);
}
.pm-mode .pm-code {
  display: inline-block;
  padding: 2px 9px;
  border-radius: 7px;
  font-family: var(--mono);
  font-weight: 700;
  font-size: .78rem;
  color: #fffdf8;
  background: var(--orange);
}
.pm-mode:nth-child(2) .pm-code { background: #1f6e8c; }
.pm-mode:nth-child(3) .pm-code { background: #6a4c93; }
.pm-mode:nth-child(4) .pm-code { background: var(--rouge); }
.pm-mode:nth-child(5) .pm-code { background: #5d6b78; }
.pm-mode h4 { font-family: var(--serif); margin: 7px 0 4px; font-size: .98rem; }
.pm-mode .pm-regle {
  display: block;
  font-family: var(--mono);
  font-size: .71rem;
  line-height: 1.35;
  color: #8a3208;
  background: var(--orange-clair);
  border-radius: 6px;
  padding: 4px 6px;
  margin-bottom: 6px;
}
.pm-mode p { margin: 0; font-size: .77rem; line-height: 1.4; color: var(--encre-douce); }

@media (max-width: 980px) {
  .pm-modes { grid-template-columns: repeat(2, 1fr); }
  .pm-grille-4 { grid-template-columns: repeat(2, 1fr); }
}
@media (max-width: 680px) {
  .pm-grille-2, .pm-grille-4, .pm-modes { grid-template-columns: 1fr; }
}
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


def _hero(sante: dict | None, infos_modele: dict | None) -> None:
    """En-tete editorial : promesse claire, etat de l'API et trois reperes."""
    seuil = float(infos_modele["threshold"]) if infos_modele else None
    seuil_chip = (
        f'<span class="pm-chip"><b>seuil {seuil:.0%}</b> de décision</span>'
        if seuil is not None
        else '<span class="pm-chip"><b>1</b> score de risque</span>'
    )
    if sante:
        etat = "modèle chargé" if sante.get("model_loaded") else "modèle absent"
        statut = (
            '<span class="pm-chip" style="border-color:#a9d3bd;background:#eef7f1;'
            f'color:#246b4e"><b>●</b> API en ligne · {etat}</span>'
        )
    else:
        statut = (
            '<span class="pm-chip" style="border-color:#e2b0a9;background:#fbe3df;'
            'color:#b23a2f"><b>▲</b> API injoignable</span>'
        )
    st.markdown(
        f"""
        <div class="pm-hero">
          <div class="pm-eyebrow">{ICONE} Maintenance prédictive · aide à la décision</div>
          <h1>PrediMaint</h1>
          <p class="pm-baseline">Anticiper la panne d'une machine à partir de ses
          capteurs, <em>sans jamais décider à votre place.</em></p>
          <div class="pm-chips">
            <span class="pm-chip"><b>10 000</b> cycles observés</span>
            {seuil_chip}
            <span class="pm-chip"><b>●</b> décision humaine</span>
            {statut}
          </div>
        </div>
        <div class="pm-etapes">
          <div class="pm-etape"><span class="pm-num">01</span>
            <h3>Relever</h3>
            <p>Capteurs du cycle en cours : températures, vitesse, couple,
            usure.</p></div>
          <div class="pm-etape"><span class="pm-num">02</span>
            <h3>Comparer</h3>
            <p>Le relevé est confronté aux plages usuelles et à 8 000 cycles
            d'entraînement.</p></div>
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


ICONE_CADENAS = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<rect x="4" y="11" width="16" height="10" rx="2"/>'
    '<path d="M8 11V7a4 4 0 0 1 8 0v4"/><circle cx="12" cy="16" r="1.2"/></svg>'
)


def _etat_api(api_url: str) -> dict | None:
    """Interroge /health sans cle ; None si l'API est injoignable."""
    try:
        return _client(api_url, "", "").health()
    except PrediMaintError:
        return None


def _infos_modele(api_url: str) -> dict | None:
    """Metadonnees publiques du modele (seuil, metriques) ; None si absent."""
    try:
        return _client(api_url, "", "").model()
    except PrediMaintError:
        return None


def _tenter_connexion(api_url: str, cle: str) -> bool:
    """Verifie la cle aupres de l'API (GET /me) et enregistre la session."""
    cle = cle.strip()
    if not cle:
        st.session_state["connexion_erreur"] = (
            "Saisissez une clé d'accès (technicien ou administrateur)."
        )
        return False
    try:
        moi = _client(api_url, cle, "").me()
    except PrediMaintError as erreur:
        if erreur.status_code == 401:
            message = (
                "Clé refusée par l'API (401). Vérifiez la clé ou utilisez une "
                "clé de démonstration."
            )
        elif erreur.status_code == 0:
            message = erreur.detail
        else:
            message = f"Erreur {erreur.status_code} : {erreur.detail}"
        st.session_state["connexion_erreur"] = message
        return False
    st.session_state["session"] = {
        "nom": str(moi.get("nom", "")),
        "role": str(moi.get("role", "technicien")),
        "cle": cle,
        "api_url": api_url,
    }
    st.session_state.pop("connexion_erreur", None)
    return True


def _cle_demo(cle: str) -> None:
    """Callback des boutons de demonstration : remplit la cle et connecte."""
    st.session_state["cle_saisie"] = cle
    st.session_state["connexion_auto"] = True


def _gate_html(infos_modele: dict | None) -> str:
    """Accueil avant connexion : roles, cles de demo et contenu de la console."""
    seuil = float(infos_modele["threshold"]) if infos_modele else 0.27
    return f"""
    <div class="pm-gate">
      <div class="pm-cadenas">{ICONE_CADENAS}</div>
      <h2>Connectez-vous pour ouvrir la console</h2>
      <p>La console vérifie votre clé auprès de l'API avant d'afficher les outils.
      Saisissez la clé dans la barre latérale, ou utilisez un bouton de démonstration
      pour comparer les deux rôles.</p>
      <div class="pm-grille-2">
        <div class="pm-role tech">
          <span class="pm-role-tag">Accès standard</span>
          <h3>● Technicien</h3>
          <ul>
            <li>Évaluer le risque de panne et lire les facteurs</li>
            <li>Consulter les fiches publiques (usure, thermique, puissance, surcharge)</li>
            <li>Signaler un incident (LLM local)</li>
          </ul>
          <p class="pm-role-note">Ne voit pas la fiche tarifaire et ne peut pas
          réindexer le corpus.</p>
        </div>
        <div class="pm-role admin">
          <span class="pm-role-tag">Accès complet</span>
          <h3>▲ Administrateur</h3>
          <ul>
            <li>Tout ce que fait le technicien</li>
            <li>Interroger aussi la fiche tarifaire des pièces</li>
            <li>Réindexer le corpus documentaire (onglet Supervision)</li>
          </ul>
          <p class="pm-role-note">La différence se voit dès la connexion : rôle
          affiché et options débloquées.</p>
        </div>
      </div>
      <div class="pm-grille-4">
        <div class="pm-feature"><span class="pm-feature-sym">◆</span>
          <b>Prédiction</b><span>Relevé, score, jauge, facteurs et piste de panne</span></div>
        <div class="pm-feature"><span class="pm-feature-sym">▲</span>
          <b>Incident</b><span>Message libre transformé en fiche structurée</span></div>
        <div class="pm-feature"><span class="pm-feature-sym">●</span>
          <b>Données</b><span>Aperçu des 10 000 cycles AI4I et de leurs plages</span></div>
        <div class="pm-feature"><span class="pm-feature-sym">▸</span>
          <b>Supervision</b><span>Santé, latence, métriques, dérive et réindexation</span></div>
      </div>
      <div class="pm-gate-keys">
        <strong>Clés de démonstration</strong> — technicien <code>{DEMO_TECH_KEY}</code>
        · administrateur <code>{DEMO_ADMIN_KEY}</code>.
        Seuil de décision du modèle : <strong>{seuil:.0%}</strong>.
        <br>Le <strong>poste de quart</strong>
        (<a href="{html.escape(WEB_URL)}" target="_blank">ouvrir</a>) est la version
        légère : prédire et interroger les fiches.
      </div>
    </div>
    """


def _session_bandeau_html(session: dict, infos_modele: dict | None) -> str:
    """Rappelle le role connecte et ce que la cle autorise."""
    admin = session["role"] == "admin"
    libelle = "Administrateur" if admin else "Technicien"
    tag = "Accès complet" if admin else "Accès standard"
    droits = (
        "tarifs des pièces et réindexation débloqués"
        if admin
        else "fiches publiques uniquement · tarifs et réindexation non accordés"
    )
    seuil = float(infos_modele["threshold"]) if infos_modele else None
    seuil_txt = f" · seuil {seuil:.0%}" if seuil is not None else ""
    return (
        f'<div class="pm-session {"admin" if admin else "tech"}">'
        f'<span class="pm-role-tag">{tag}</span>'
        f'<span>Connecté en tant que <b>{html.escape(libelle)}</b> '
        f'({html.escape(session["nom"])}) · {droits}{seuil_txt}</span></div>'
    )


def _guide_score_html(seuil: float) -> str:
    """Affiche la jauge de lecture du score tant qu'aucun releve n'est envoye."""
    seuil = max(0.0, min(1.0, seuil))
    pct = seuil * 100.0
    bas = pct / 2.0
    haut = 100.0 - 2.0 * bas
    return f"""
    <div class="pm-guide">
      <h3>Le score s'affichera ici</h3>
      <p>Remplissez le relevé puis cliquez sur « Évaluer le risque de panne ».
      Le modèle compare vos capteurs à 8 000 cycles d'entraînement et rend une
      probabilité de panne pour ce cycle.</p>
      <div class="pm-zone-bar" aria-hidden="true">
        <div class="z-verte" style="width:{bas:.1f}%"></div>
        <div class="z-ambre" style="width:{bas:.1f}%"></div>
        <div class="z-rouge" style="width:{haut:.1f}%"></div>
      </div>
      <div class="pm-zone-legende">
        <span class="pm-zone-pill verte">● Faible &lt; {bas:.1f}%</span>
        <span class="pm-zone-pill ambre">◆ Modéré {bas:.1f}–{pct:.1f}%</span>
        <span class="pm-zone-pill rouge">▲ Élevé ≥ {pct:.1f}%</span>
      </div>
      <p style="margin-top:10px">Le seuil de <strong>{seuil:.0%}</strong> est réglé
      pour ne rater aucune panne utile, quitte à déclencher quelques vérifications
      inutiles. Un relevé très dégradé grimpe donc vite au-delà de 70 %.</p>
    </div>
    """


def _reperes_html() -> str:
    """Cinq mecanismes de panne et regles constructeur, en reperes metier."""
    return """
    <div class="pm-section" style="margin-top:24px">
      <div class="pm-kicker">Repères métier</div>
      <h2>Pourquoi le risque monte : cinq mécanismes de panne</h2>
      <p>Seuls 3,4 % des cycles AI4I tombent en panne : un relevé ordinaire donne
      un score proche de 0. Le score grimpe quand le relevé se rapproche d'un de
      ces motifs. Ces règles aident à lire un score et à choisir la fiche ; le
      modèle, lui, apprend seul.</p>
    </div>
    <div class="pm-modes">
      <div class="pm-mode"><span class="pm-code">TWF</span><h4>Usure de l'outil</h4>
        <span class="pm-regle">Usure ≥ 200 min</span>
        <p>L'outil est en fin de vie : surface dégradée, bruit de coupe, vibrations.
        Changer l'outil et remettre le compteur à zéro.</p></div>
      <div class="pm-mode"><span class="pm-code">HDF</span><h4>Dissipation thermique</h4>
        <span class="pm-regle">Écart process − air &lt; 8,6 K<br>et vitesse &lt; 1 380 tr/min</span>
        <p>La chaleur ne s'évacue pas : la machine tourne trop lentement avec un
        écart thermique trop faible. Vérifier refroidissement et ventilation.</p></div>
      <div class="pm-mode"><span class="pm-code">PWF</span><h4>Puissance hors plage</h4>
        <span class="pm-regle">Moins de 3 500 W<br>ou plus de 9 000 W</span>
        <p>Le moteur travaille trop peu ou trop fort pour la gamme. Contrôler le
        variateur, la charge et la mécanique.</p></div>
      <div class="pm-mode"><span class="pm-code">OSF</span><h4>Surcharge mécanique</h4>
        <span class="pm-regle">Usure × couple &gt; 11 000</span>
        <p>Un outil usé associé à un couple élevé dépasse la limite de charge.
        Réduire la charge et vérifier l'outil.</p></div>
      <div class="pm-mode"><span class="pm-code">RNF</span><h4>Panne aléatoire</h4>
        <span class="pm-regle">Environ 0,1 % des cycles</span>
        <p>Aucun capteur ne l'annonce : c'est le résidu imprévisible. Seule la
        maintenance préventive régulière limite son impact.</p></div>
    </div>
    """


def _format_valeur(valeur: float, infos: tuple) -> str:
    _, _, _, unite, decimales, _, _ = infos
    if decimales == 0:
        return f"{valeur:,.0f}".replace(",", " ") + unite
    return f"{valeur:.{decimales}f}".replace(".", ",") + unite


def _comparateur(charge: dict) -> tuple[pd.DataFrame, list[str]]:
    """Compare le releve aux plages usuelles AI4I et aux regles constructeur."""
    lignes: list[dict[str, str]] = []
    for cle, infos in PLAGES_USUELLES.items():
        libelle, mini, maxi, _, _, mini_api, maxi_api = infos
        valeur = float(charge[cle])
        if valeur < mini_api or valeur > maxi_api:
            etat = "▲ Hors plage API"
        elif cle == "tool_wear_min" and valeur >= 200:
            etat = "▲ Usure critique (≥ 200)"
        elif mini <= valeur <= maxi:
            etat = "● Dans la plage"
        else:
            etat = "◆ À surveiller"
        plage = f"{mini:g} – {maxi:g}".replace(".", ",")
        lignes.append(
            {
                "Capteur": libelle,
                "Votre valeur": _format_valeur(valeur, infos),
                "Plage usuelle": plage + infos[3],
                "État": etat,
            }
        )

    air = float(charge["air_temperature_k"])
    process = float(charge["process_temperature_k"])
    rpm = float(charge["rotational_speed_rpm"])
    couple = float(charge["torque_nm"])
    usure = float(charge["tool_wear_min"])
    ecart = process - air
    puissance = couple * rpm * (2.0 * 3.141592653589793 / 60.0)
    usure_couple = usure * couple

    lignes.extend(
        [
            {
                "Capteur": "Écart thermique (process − air)",
                "Votre valeur": f"{ecart:.1f} K".replace(".", ","),
                "Plage usuelle": "≈ 10 K · HDF si < 8,6 K",
                "État": "▲ HDF" if ecart < 8.6 else "● Contexte",
            },
            {
                "Capteur": "Puissance estimée",
                "Votre valeur": f"{puissance:,.0f} W".replace(",", " "),
                "Plage usuelle": "3 500 – 9 000 W",
                "État": (
                    "▲ PWF"
                    if puissance < 3_500 or puissance > 9_000
                    else "● Dans la plage"
                ),
            },
            {
                "Capteur": "Usure × couple",
                "Votre valeur": f"{usure_couple:,.0f}".replace(",", " "),
                "Plage usuelle": "OSF si > 11 000",
                "État": "▲ OSF" if usure_couple > 11_000 else "● Sous le seuil",
            },
        ]
    )
    regles = []
    if usure >= 200:
        regles.append("TWF")
    if ecart < 8.6 and rpm < 1_380:
        regles.append("HDF")
    if puissance < 3_500 or puissance > 9_000:
        regles.append("PWF")
    if usure_couple > 11_000:
        regles.append("OSF")
    return pd.DataFrame(lignes), regles


def _pied_html() -> str:
    return (
        '<div class="pm-pied"><b>PrediMaint 1.0.0</b> · Projet académique · '
        "Aide à la décision : aucun arrêt n'est déclenché automatiquement.</div>"
    )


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
    session = st.session_state.get("session")
    if session is None:
        st.markdown("### Connexion")
        st.session_state.setdefault("api_url_saisie", API_URL)
        st.session_state.setdefault("cle_saisie", "")
        api_url_saisie = st.text_input("URL de l'API", key="api_url_saisie")
        cle_saisie = st.text_input(
            "Clé d'accès",
            key="cle_saisie",
            type="password",
            placeholder="technician321 ou admin321",
            help=(
                "La console vérifie la clé auprès de l'API (GET /me) avant "
                "d'afficher les outils et indique votre rôle."
            ),
        )
        st.markdown(
            '<div class="pm-side-cles"><b>Clés de démonstration</b><br>'
            f"Technicien : <code>{DEMO_TECH_KEY}</code><br>"
            f"Administrateur : <code>{DEMO_ADMIN_KEY}</code></div>",
            unsafe_allow_html=True,
        )
        st.button(
            "Clé technicien de démo",
            key="btn_demo_tech",
            on_click=_cle_demo,
            args=(DEMO_TECH_KEY,),
        )
        st.button(
            "Clé admin de démo",
            key="btn_demo_admin",
            on_click=_cle_demo,
            args=(DEMO_ADMIN_KEY,),
        )
        if st.button("Se connecter", type="primary", key="btn_connexion"):
            if _tenter_connexion(api_url_saisie, cle_saisie):
                st.rerun()
        if st.session_state.pop("connexion_auto", False):
            if _tenter_connexion(api_url_saisie, st.session_state.get("cle_saisie", "")):
                st.rerun()
        erreur_connexion = st.session_state.get("connexion_erreur")
        if erreur_connexion:
            st.markdown(
                f'<div class="pm-side-erreur">▲ {html.escape(erreur_connexion)}</div>',
                unsafe_allow_html=True,
            )
        sante_sidebar = _etat_api(api_url_saisie)
        if sante_sidebar:
            etat = (
                "modèle chargé"
                if sante_sidebar.get("model_loaded")
                else "modèle absent"
            )
            version = html.escape(str(sante_sidebar.get("version", "?")))
            st.markdown(
                f'<div class="pm-side-statut en-ligne">● API joignable · {etat} '
                f"· v{version}</div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="pm-side-statut hors-ligne">▲ API injoignable à '
                f"{html.escape(api_url_saisie)}</div>",
                unsafe_allow_html=True,
            )
    else:
        role = session["role"]
        admin = role == "admin"
        if admin:
            droits_html = (
                "<b>▲ Administrateur</b> · accès complet"
                "<ul><li>Prédire et expliquer le risque</li>"
                "<li>Interroger toutes les fiches, tarifs compris</li>"
                "<li>Réindexer le corpus (onglet Supervision)</li></ul>"
            )
        else:
            droits_html = (
                "<b>● Technicien</b> · accès standard"
                "<ul><li>Prédire et expliquer le risque</li>"
                "<li>Interroger les fiches publiques</li>"
                "<li>Tarifs et réindexation non accordés</li></ul>"
            )
        st.markdown(
            f'<div class="pm-side-role {"admin" if admin else "tech"}">'
            f"{droits_html}</div>",
            unsafe_allow_html=True,
        )
        sante_sidebar = _etat_api(session["api_url"])
        if sante_sidebar:
            etat = (
                "modèle chargé"
                if sante_sidebar.get("model_loaded")
                else "modèle absent"
            )
            version = html.escape(str(sante_sidebar.get("version", "?")))
            st.markdown(
                f'<div class="pm-side-statut en-ligne">● API joignable · {etat} '
                f"· v{version}</div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="pm-side-statut hors-ligne">▲ API injoignable</div>',
                unsafe_allow_html=True,
            )
        if st.button("Se déconnecter", key="btn_deconnexion"):
            for cle in ("session", "prediction", "dernier_releve", "connexion_erreur"):
                st.session_state.pop(cle, None)
            st.session_state["cle_saisie"] = ""
            st.rerun()

    api_url_affichee = (
        session["api_url"]
        if session is not None
        else st.session_state.get("api_url_saisie", API_URL)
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
        f'<p><a href="{html.escape(api_url_affichee.rstrip("/"))}/docs" target="_blank">'
        "Documentation technique de l'API</a></p>"
        "</div>",
        unsafe_allow_html=True,
    )
    st.caption(
        "Ollama est optionnel : sans LLM local, l'assistant renvoie l'extrait "
        "de fiche le plus proche (recherche TF-IDF hors ligne)."
    )

session = st.session_state.get("session")
api_url = (
    session["api_url"] if session is not None else st.session_state.get("api_url_saisie", API_URL)
)
sante_publique = _etat_api(api_url)
infos_modele = (
    _infos_modele(api_url)
    if sante_publique and sante_publique.get("model_loaded")
    else None
)
_hero(sante_publique, infos_modele)

if session is None:
    st.markdown(_gate_html(infos_modele), unsafe_allow_html=True)
    st.markdown(_pied_html(), unsafe_allow_html=True)
    st.stop()

admin = session["role"] == "admin"
api = _client(api_url, session["cle"], session["cle"] if admin else "")
st.markdown(_session_bandeau_html(session, infos_modele), unsafe_allow_html=True)
seuil = float(infos_modele["threshold"]) if infos_modele else 0.27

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
            min_value=250.0,
            max_value=350.0,
            value=298.1,
            step=0.1,
            format="%.1f",
            help="Température ambiante autour de la machine (usuel : 295–305 K).",
        )
        process = col3.number_input(
            "Température du process (K)",
            min_value=250.0,
            max_value=400.0,
            value=308.6,
            step=0.1,
            format="%.1f",
            help="Température du cycle de fabrication (usuel : 306–314 K).",
        )
        rpm = col1.number_input(
            "Vitesse de rotation (tr/min)",
            min_value=0.0,
            max_value=10_000.0,
            value=1551.0,
            step=10.0,
            format="%.0f",
            help="Vitesse de la broche (usuel : 1 168–2 886 tr/min).",
        )
        torque = col2.number_input(
            "Couple (N·m)",
            min_value=0.0,
            max_value=500.0,
            value=42.8,
            step=1.0,
            format="%.1f",
            help="Effort de coupe mesuré sur l'outil (usuel : 3,8–76,6 N·m).",
        )
        wear = col3.number_input(
            "Usure de l'outil (min)",
            min_value=0.0,
            max_value=10_000.0,
            value=0.0,
            step=1.0,
            format="%.0f",
            help="Temps d'utilisation cumulé de l'outil (alerte TWF dès 200 min).",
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
            st.session_state.pop("prediction", None)
            _afficher_erreur(erreur)

    resultat = st.session_state.get("prediction")
    releve = st.session_state.get("dernier_releve")
    mode = resultat.get("likely_mode") if resultat else None

    if resultat:
        st.markdown(_resultat_html(resultat), unsafe_allow_html=True)
        if mode:
            nom_mode = MODES_FR.get(mode, mode)
            st.info(
                f"**Piste de panne : {nom_mode} ({mode}).** D'après les seuils "
                "du constructeur, ce n'est pas une certitude du modèle : c'est "
                "un point de départ pour consulter la fiche de maintenance."
            )

        _section(
            "Étape 2 · comparer",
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

        if releve:
            st.markdown(
                '<p class="pm-note-centre" style="margin-top:16px">'
                "<strong>Votre relevé face aux plages usuelles</strong><br>"
                "Comparaison avec les plages du jeu AI4I et les règles "
                "constructeur : un repère métier, pas le score du modèle.</p>",
                unsafe_allow_html=True,
            )
            tableau_comparaison, regles_actives = _comparateur(releve)
            st.dataframe(tableau_comparaison, hide_index=True, width="stretch")
            if regles_actives:
                st.warning(
                    "Règles constructeur déclenchées : "
                    + ", ".join(regles_actives)
                    + ". Le modèle peut aussi s'appuyer sur d'autres combinaisons."
                )
            else:
                st.success(
                    "Aucune règle constructeur déclenchée : le relevé reste dans "
                    "les plages usuelles."
                )
            with st.expander("Détails techniques — score, contributions et seuil"):
                st.caption(
                    "Réponse brute de POST /predict. La valeur « poids » ci-dessus "
                    "est une approximation heuristique ; /explain fournit la "
                    "contribution détaillée de chaque variable."
                )
                st.json(resultat)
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
    else:
        st.markdown(_guide_score_html(seuil), unsafe_allow_html=True)

    # --- Assistant documentaire -------------------------------------------
    _section(
        "Étape 3 · agir",
        "Que faire maintenant ?",
        "Interrogez les fiches de maintenance : symptômes, procédure, "
        "pièces. Les réponses citent toujours leurs sources.",
    )
    question = st.text_input(
        "Votre question (symptôme, mode de panne, procédure)",
        value=(
            f"Symptômes et procédure pour le mode {mode} ?"
            if mode
            else "Que faire si l'usure de l'outil dépasse 200 minutes ?"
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
    st.caption(
        "Exemples : « Que faire si l'usure de l'outil dépasse 200 minutes ? » "
        "ou, avec la clé admin, « Combien coûte un roulement 6205 ? »."
    )
    if st.button("Chercher dans les fiches") and question.strip():
        try:
            contenu = api.assistant(
                question,
                failure_mode=mode,
                use_llm=use_llm,
                admin=admin,
                timeout=300,
            )
        except PrediMaintError as erreur:
            _afficher_erreur(erreur)
        else:
            if contenu.get("refused"):
                st.warning(contenu["answer"])
                if not admin and re.search(
                    r"tarif|prix|co[uû]t|combien", question, flags=re.IGNORECASE
                ):
                    st.info(
                        "Cette question porte sur les tarifs ou le coût des pièces : "
                        "la fiche tarifaire est réservée au rôle administrateur. "
                        "Déconnectez-vous puis reconnectez-vous avec la clé admin "
                        "pour comparer les deux rôles."
                    )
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

    st.markdown(_reperes_html(), unsafe_allow_html=True)
    with st.expander("Voir les plages normales des capteurs (AI4I)"):
        normes = pd.DataFrame(
            [
                {
                    "Capteur": "Température de l'air",
                    "Plage usuelle": "295 – 305 K",
                    "Ce qui fait monter le risque": (
                        "Contexte : sert surtout à calculer l'écart thermique."
                    ),
                },
                {
                    "Capteur": "Température du process",
                    "Plage usuelle": "306 – 314 K",
                    "Ce qui fait monter le risque": (
                        "Écart process − air < 8,6 K avec vitesse basse : HDF."
                    ),
                },
                {
                    "Capteur": "Vitesse de rotation",
                    "Plage usuelle": "1 168 – 2 886 tr/min",
                    "Ce qui fait monter le risque": (
                        "Sous 1 380 tr/min avec faible écart thermique : HDF ; "
                        "pèse aussi dans la puissance."
                    ),
                },
                {
                    "Capteur": "Couple",
                    "Plage usuelle": "3,8 – 76,6 N·m",
                    "Ce qui fait monter le risque": (
                        "Élevé avec usure forte : OSF ; extrême : PWF."
                    ),
                },
                {
                    "Capteur": "Usure de l'outil",
                    "Plage usuelle": "0 – 253 min",
                    "Ce qui fait monter le risque": (
                        "Dès 200 min : TWF ; multipliée par le couple : OSF."
                    ),
                },
                {
                    "Capteur": "Puissance (calculée)",
                    "Plage usuelle": "3 500 – 9 000 W",
                    "Ce qui fait monter le risque": (
                        "Sous 3 500 W ou au-dessus de 9 000 W : PWF."
                    ),
                },
            ]
        )
        st.dataframe(normes, hide_index=True, width="stretch")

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
    if not admin:
        st.info(
            "Votre clé est celle d'un technicien : la réindexation est réservée "
            "au rôle administrateur. Reconnectez-vous avec la clé admin pour "
            "débloquer ce bouton et comparer les deux rôles."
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

st.markdown(_pied_html(), unsafe_allow_html=True)
