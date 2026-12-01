"""Tests hors ligne : réessais Gemini, modèles de repli, nouvelle demande si ids invalides.

Aucun appel réseau : executer_gemini est simulé. Lancer :
    python backend/tests/test_fiabilite_gemini.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.pop("GEMINI_API_KEY", None)
for variable in ("GEMINI_MODEL", "GEMINI_MODEL_TENUE", "GEMINI_MODELES_SECOURS"):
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


class Horloge:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def dormir(self, s):
        self.t += s


def scenario(etapes, duree_appel=1.0):
    """etapes : liste de (dict | raison d'erreur). Renvoie (résultat|exception, appels, horloge)."""
    horloge = Horloge()
    appels = []
    file = list(etapes)

    def faux_executer(contenus, instruction, schema, temperature, image=False, modele=None, delai_ms=None):
        appels.append({"modele": modele, "correction": "ATTENTION" in contenus, "delai_ms": delai_ms})
        horloge.t += duree_appel
        etape = file.pop(0) if file else "indisponible"
        if isinstance(etape, str):
            raise fa.GeminiIndisponible(etape, f"erreur {etape}")
        return etape, modele

    original = fa.executer_gemini
    fa.executer_gemini = faux_executer
    try:
        sortie = fa.demander_tenue_fiable("donnees", GARDE_ROBE, [], attendre=horloge.dormir, horloge=horloge)
    except fa.GeminiIndisponible as erreur:
        sortie = erreur
    finally:
        fa.executer_gemini = original
    return sortie, appels, horloge


os.environ["GEMINI_API_KEY"] = "cle-factice-de-test"
DEFAUT = fa.MODELE_GEMINI_DEFAUT

# 1. Réponse immédiate
sortie, appels, _ = scenario([BONNE])
verifier("succès direct -> 1 appel", isinstance(sortie, tuple) and len(appels) == 1 and appels[0]["modele"] == DEFAUT)

# 2. 503 puis succès sur le même modèle
sortie, appels, h = scenario(["indisponible", "indisponible", BONNE])
verifier("503 x2 puis succès, même modèle", isinstance(sortie, tuple) and len(appels) == 3
         and all(a["modele"] == DEFAUT for a in appels), f"{h.t:.1f}s")

# 3. Surcharge persistante -> modèle de repli
sortie, appels, _ = scenario(["indisponible"] * fa.ESSAIS_PAR_MODELE + [BONNE])
verifier("surcharge persistante -> modèle de repli", isinstance(sortie, tuple)
         and sortie[1] == fa.MODELES_GEMINI_SECOURS_DEFAUT[0], [a["modele"] for a in appels])

# 4. Quota -> modèle suivant immédiatement
sortie, appels, _ = scenario(["quota", BONNE])
verifier("quota 429 -> modèle suivant sans réessai", isinstance(sortie, tuple) and len(appels) == 2
         and appels[1]["modele"] != DEFAUT)

# 5. Ids inventés -> nouvelle demande avec correction
sortie, appels, _ = scenario([INVENTEE, BONNE])
verifier("id inventé -> redemande corrigée puis succès", isinstance(sortie, tuple) and len(appels) == 2
         and appels[1]["correction"] and appels[1]["modele"] == DEFAUT)

# 6. Ids inventés deux fois -> modèle suivant
sortie, appels, _ = scenario([INVENTEE, INVENTEE, BONNE])
verifier("id inventé x2 -> modèle suivant", isinstance(sortie, tuple) and appels[2]["modele"] != DEFAUT
         and not appels[2]["correction"])

# 7. Clé invalide -> arrêt immédiat
sortie, appels, _ = scenario(["cle_invalide", BONNE])
verifier("clé invalide -> pas de réessai", isinstance(sortie, fa.GeminiIndisponible)
         and sortie.raison == "cle_invalide" and len(appels) == 1)

# 8. Tout échoue -> GeminiIndisponible et budget respecté
sortie, appels, h = scenario(["indisponible"] * 50, duree_appel=6.0)
verifier("tout échoue -> erreur, budget respecté", isinstance(sortie, fa.GeminiIndisponible)
         and h.t <= fa.BUDGET_GEMINI_TENUE_S, f"{len(appels)} appels, {h.t:.1f}s")

# 9. Délai par appel jamais supérieur au temps restant
verifier("délai par appel <= budget restant", all(a["delai_ms"] <= fa.DELAI_GEMINI_MS for a in appels))

# 10. Refus motivé (possible=false) accepté tel quel
REFUS = {"possible": False, "candidates": [], "explication": "Rien pour le sport.", "manque": "baskets"}
sortie, appels, _ = scenario([REFUS])
verifier("possible=false -> accepté sans réessai", isinstance(sortie, tuple) and len(appels) == 1)

# 11. Ordre des modèles et variables d'environnement
os.environ["GEMINI_MODEL_TENUE"] = "modele-tenue"
os.environ["GEMINI_MODELES_SECOURS"] = "m-a, m-b ,modele-tenue"
verifier("ordre des modèles configurable", fa.modeles_tenue() == ["modele-tenue", DEFAUT, "m-a", "m-b"],
         fa.modeles_tenue())
os.environ.pop("GEMINI_MODEL_TENUE")
os.environ.pop("GEMINI_MODELES_SECOURS")
verifier("ordre par défaut", fa.modeles_tenue() == [DEFAUT] + list(fa.MODELES_GEMINI_SECOURS_DEFAUT))

# 12. Erreur finale : la vraie raison plutôt que « modèle introuvable »
sortie, appels, _ = scenario(["quota", "modele_introuvable", "modele_introuvable", "modele_introuvable"])
verifier("erreur finale = quota (pas 404 des modèles de repli)", isinstance(sortie, fa.GeminiIndisponible)
         and sortie.raison == "quota" and "essais" in sortie.message, sortie.message if isinstance(sortie, Exception) else "")

# 13. Secours : « autre tenue » ne redonne pas la même combinaison
GR = [v("h1", "haut"), v("h2", "haut"), v("b1", "bas"), v("c1", "chaussures")]
for x in GR:
    x["style"] = "casual"
memes = 0
for _ in range(30):
    sel = fa.tenue_secours("sortie", GR, ["h1", "b1", "c1"])
    memes += sel["haut"]["id"] == "h1"
verifier("secours : autre tenue différente si possible", memes == 0, f"{memes}/30 identiques")

os.environ.pop("GEMINI_API_KEY", None)

reussis = sum(1 for _, ok in resultats if ok)
print(f"\n{reussis}/{len(resultats)} tests réussis")
sys.exit(0 if reussis == len(resultats) else 1)
