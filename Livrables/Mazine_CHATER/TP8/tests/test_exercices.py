"""Tests des fonctions ajoutées pour les exercices du TP8."""
from exos.outils import chercher_mots, mots_clefs, nettoyer
from maintai.llm import extraire_incident
from tests.test_llm import VALIDE, faux_llm


def test_nettoyer_retire_les_backticks_json():
    encadre = "```json\n" + VALIDE + "\n```"
    assert nettoyer(encadre) == VALIDE


def test_nettoyer_laisse_un_json_propre_inchange():
    assert nettoyer("  " + VALIDE + "\n") == VALIDE


def test_un_faux_llm_encadre_devient_un_incident_apres_nettoyage():
    appel = faux_llm("```json\n" + VALIDE + "\n```")
    incident = extraire_incident("la presse 3 chauffe, 85 °C", lambda consigne: nettoyer(appel(consigne)))
    assert incident.machine == "presse 3"
    assert incident.symptome == "surchauffe"


def test_un_incident_valide_mais_faux_passe_le_schema():
    """Exercice 1 : le faux LLM rend un JSON valide, mais l'urgence est fausse.

    Le test passe : le schéma vérifie la forme (champs, types, bornes), pas le sens.
    """
    faux = '{"machine": "la presse 3", "symptome": "vibration", "urgence": 3, "temperature_c": 85}'
    incident = extraire_incident("Compresseur C2 : bruit au démarrage, rien d'urgent", faux_llm(faux))
    assert incident.machine == "la presse 3"          # mauvaise machine
    assert incident.symptome == "vibration"           # au lieu de « bruit »
    assert incident.urgence == 3                      # alors que le message dit « rien d'urgent »


def test_mots_clefs_ignore_les_petits_mots_et_la_ponctuation():
    assert mots_clefs("Que faire si la vibration dépasse 15 mm/s ?") == {"faire", "vibration", "dépasse"}


def test_chercher_mots_classe_par_nombre_de_mots_communs():
    morceaux = [
        {"source": "a.md", "texte": "vibration du palier"},
        {"source": "b.md", "texte": "chiffons et graisse"},
        {"source": "c.md", "texte": "la vibration dépasse le seuil"},
    ]
    resultats = chercher_mots("vibration dépasse le seuil", morceaux, k=2)
    assert resultats[0]["source"] == "c.md"
    assert resultats[0]["score"] == 3
