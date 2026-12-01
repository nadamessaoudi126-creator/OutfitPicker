"""Tests hors ligne : Azure OpenAI en premier, puis Gemini, puis secours.

Aucun appel réseau : l'envoi HTTP et Gemini sont simulés. Lancer :
    python backend/tests/test_azure_openai.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for variable in ("GEMINI_API_KEY", "GEMINI_MODEL", "GEMINI_MODEL_TENUE", "GEMINI_MODELES_SECOURS",
                 "AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_KEY", "AZURE_OPENAI_DEPLOYMENT"):
    os.environ.pop(variable, None)

import function_app as fa  # noqa: E402

resultats = []


def verifier(nom, condition, detail=""):
    resultats.append((nom, bool(condition)))
    print(("OK  " if condition else "ECHEC ") + nom + (f"  [{detail}]" if detail else ""))


def v(i, cat):
    return {"id": i, "nom": i, "categorie": cat, "couleur": "noir", "style": "chic", "photo": f"{i}.jpg"}


GARDE_ROBE = [v("h1", "haut"), v("b1", "bas"), v("c1", "chaussures")]
BONNE = {"possible": True, "candidates": [{"haut_id": "h1", "bas_id": "b1", "chaussures_id": "c1",
                                           "veste_id": "", "explication": "ok", "note_style": 8}],
         "explication": "ok", "manque": ""}
INVENTEE = {"possible": True, "candidates": [{"haut_id": "ZZZ", "bas_id": "b1", "chaussures_id": "c1",
                                              "veste_id": "", "explication": "x", "note_style": 8}],
            "explication": "", "manque": ""}


def reponse_ok(contenu, finish="stop"):
    texte = contenu if isinstance(contenu, str) else json.dumps(contenu)
    return 200, json.dumps({"choices": [{"finish_reason": finish, "message": {"content": texte}}]})


def faux_envoi(reponses, journal):
    file = list(reponses)

    def envoyer(url, entetes, corps, delai_s):
        journal.append({"url": url, "entetes": entetes, "corps": json.loads(corps), "delai_s": delai_s})
        r = file.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    return envoyer


def configurer(endpoint="https://ai-test.openai.azure.com/"):
    os.environ["AZURE_OPENAI_ENDPOINT"] = endpoint
    os.environ["AZURE_OPENAI_KEY"] = "cle-factice"
    os.environ["AZURE_OPENAI_DEPLOYMENT"] = "deploiement-test"


def appel_direct(reponses):
    journal = []
    try:
        sortie = fa.executer_azure_openai("donnees", "consigne", fa.SCHEMA_REPONSE_GEMINI, 0.6,
                                          envoyer=faux_envoi(reponses, journal))
    except fa.GeminiIndisponible as e:
        sortie = e
    return sortie, journal


configurer()

# 1. Adresse v1 construite depuis différentes formes d'endpoint
verifier("url depuis endpoint simple",
         fa.url_azure_openai("https://x.openai.azure.com/") == "https://x.openai.azure.com/openai/v1/chat/completions")
verifier("url depuis endpoint avec /openai/...",
         fa.url_azure_openai("https://x.cognitiveservices.azure.com/openai/deployments/d/chat/completions?api-version=1")
         == "https://x.cognitiveservices.azure.com/openai/v1/chat/completions")

# 2. Succès : clé dans l'en-tête, modèle = déploiement, JSON demandé
sortie, journal = appel_direct([reponse_ok(BONNE)])
verifier("succès -> (résultat, déploiement)", sortie == (BONNE, "deploiement-test"))
verifier("en-tête api-key + model + json_object",
         journal[0]["entetes"]["api-key"] == "cle-factice" and journal[0]["corps"]["model"] == "deploiement-test"
         and journal[0]["corps"]["response_format"] == {"type": "json_object"})

# 3. Modèle qui refuse temperature -> réessai sans
sortie, journal = appel_direct([(400, '{"error":{"message":"Unsupported value: temperature"}}'), reponse_ok(BONNE)])
verifier("400 temperature -> réessai sans temperature",
         isinstance(sortie, tuple) and len(journal) == 2 and "temperature" not in journal[1]["corps"])

# 4. Codes d'erreur
for code, raison in ((401, "cle_invalide"), (404, "modele_introuvable"), (429, "quota"), (503, "indisponible")):
    sortie, _ = appel_direct([(code, "{}")])
    verifier(f"HTTP {code} -> {raison}", isinstance(sortie, fa.GeminiIndisponible) and sortie.raison == raison)

# 5. JSON entouré de ``` accepté ; texte non JSON refusé
sortie, _ = appel_direct([reponse_ok("```json\n" + json.dumps(BONNE) + "\n```")])
verifier("JSON entre ``` accepté", isinstance(sortie, tuple))
sortie, _ = appel_direct([reponse_ok("pas du json")])
verifier("réponse non JSON -> reponse_invalide", isinstance(sortie, fa.GeminiIndisponible)
         and sortie.raison == "reponse_invalide")

# 6. Délai réseau
sortie, _ = appel_direct([TimeoutError("timed out")])
verifier("timeout -> delai", isinstance(sortie, fa.GeminiIndisponible) and sortie.raison == "delai")


# 7. Enchaînement Azure -> Gemini -> erreur combinée
def enchainement(azure_etapes, gemini_etape):
    appels = {"azure": 0, "gemini": 0}
    file = list(azure_etapes)

    def faux_azure(contenu, instruction, schema, temperature, delai_s=None, envoyer=None):
        appels["azure"] += 1
        e = file.pop(0)
        if isinstance(e, str):
            raise fa.GeminiIndisponible(e, f"azure {e}")
        return e, "deploiement-test"

    def faux_gemini(contenu, vetements, precedents, **_):
        appels["gemini"] += 1
        if isinstance(gemini_etape, str):
            raise fa.GeminiIndisponible(gemini_etape, f"gemini {gemini_etape}")
        return gemini_etape, "gemini-modele"

    orig = fa.executer_azure_openai, fa.demander_tenue_fiable, fa.time.sleep
    fa.executer_azure_openai, fa.demander_tenue_fiable = faux_azure, faux_gemini
    fa.time.sleep = lambda s: None
    try:
        try:
            sortie = fa.demander_tenue_ia("donnees", GARDE_ROBE, [])
        except fa.GeminiIndisponible as e:
            sortie = e
    finally:
        fa.executer_azure_openai, fa.demander_tenue_fiable, fa.time.sleep = orig
    return sortie, appels


# demander_tenue_azure a reçu time.sleep par défaut à sa définition : on le remplace
fa.demander_tenue_azure.__defaults__ = (lambda s: None, fa.time.monotonic)

sortie, appels = enchainement([BONNE], BONNE)
verifier("Azure configuré -> source azure_openai, Gemini non appelé",
         isinstance(sortie, tuple) and sortie[2] == "azure_openai" and appels["gemini"] == 0)

sortie, appels = enchainement([INVENTEE, BONNE], BONNE)
verifier("Azure id inventé -> redemande puis succès", isinstance(sortie, tuple) and sortie[2] == "azure_openai"
         and appels["azure"] == 2)

sortie, appels = enchainement(["indisponible", BONNE], BONNE)
verifier("Azure 503 -> un réessai puis succès", isinstance(sortie, tuple) and appels["azure"] == 2)

sortie, appels = enchainement(["modele_introuvable"], BONNE)
verifier("Azure introuvable -> Gemini prend le relais", isinstance(sortie, tuple) and sortie[2] == "gemini"
         and appels["azure"] == 1)

sortie, appels = enchainement(["quota"], "quota")
verifier("Azure et Gemini en échec -> message combiné", isinstance(sortie, fa.GeminiIndisponible)
         and "Azure OpenAI" in sortie.message and "Gemini" in sortie.message, getattr(sortie, "message", ""))

for nom in ("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_KEY", "AZURE_OPENAI_DEPLOYMENT"):
    os.environ.pop(nom)
sortie, appels = enchainement([BONNE], BONNE)
verifier("Azure non configuré -> Gemini directement", isinstance(sortie, tuple) and sortie[2] == "gemini"
         and appels["azure"] == 0)

reussis = sum(1 for _, ok in resultats if ok)
print(f"\n{reussis}/{len(resultats)} tests réussis")
sys.exit(0 if reussis == len(resultats) else 1)
