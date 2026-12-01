"""Tests hors ligne de suggestion-tenue (aucun appel réseau, aucune donnée réelle)."""
import json
import os
import sys

# Lancer depuis n'importe où : python backend/tests/test_suggestion.py
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.pop("GEMINI_API_KEY", None)

import azure.functions as func  # noqa: E402
import function_app as fa  # noqa: E402
APPEL_GEMINI_ORIGINAL = fa.appeler_gemini
from google.genai import errors as ge  # noqa: E402

resultats = []


def verifier(nom, condition, detail=""):
    resultats.append((nom, bool(condition)))
    print(("OK  " if condition else "ECHEC ") + nom + (f"  [{detail}]" if detail else ""))


def v(i, nom, cat, style, couleur="noir"):
    return {"id": i, "nom": nom, "categorie": cat, "couleur": couleur,
            "style": style, "photo": f"{i}.jpg"}


GARDE_ROBE_ACTUELLE = [  # reflet de la garde-robe réelle (tout « chic »)
    v("h1", "top", "haut", "chic"),
    v("b1", "pontalon", "bas", "chic", "bleu"),
    v("c1", "leopard", "chaussures", "chic"),
]

GARDE_ROBE_VARIEE = [
    v("h1", "top", "haut", "chic"),
    v("h2", "t-shirt blanc", "haut", "casual", "blanc"),
    v("h3", "maillot", "haut", "sportif", "bleu"),
    v("h4", "chemise", "haut", "professionnel", "blanc"),
    v("b1", "pantalon tailleur", "bas", "professionnel", "noir"),
    v("b2", "jean", "bas", "casual", "bleu"),
    v("b3", "jogging", "bas", "sportif", "gris"),
    v("c1", "escarpins", "chaussures", "chic"),
    v("c2", "baskets", "chaussures", "sportif", "blanc"),
    v("c3", "mocassins", "chaussures", "professionnel", "marron"),
    v("v1", "blazer", "veste", "professionnel", "noir"),
]


def appeler(evenement, precedent=""):
    params = {"evenement": evenement}
    if precedent:
        params["precedent"] = precedent
    req = func.HttpRequest("GET", "/api/suggestion-tenue", params=params, body=b"",
                           headers={"X-OutfitPicker-Utilisateur": "test@example.com"})
    rep = fa.suggestion_tenue(req)
    return rep.status_code, json.loads(rep.get_body())


# 1. Validation des réponses Gemini
try:
    fa.valider_reponse_gemini({"possible": True, "haut_id": "INVENTE", "bas_id": "b1",
                               "chaussures_id": "c1", "veste_id": "", "explication": "x"},
                              GARDE_ROBE_VARIEE)
    verifier("id inventé rejeté", False)
except fa.GeminiIndisponible as e:
    verifier("id inventé rejeté", e.raison == "ids_invalides")

try:
    fa.valider_reponse_gemini({"possible": True, "haut_id": "b2", "bas_id": "b1",
                               "chaussures_id": "c1", "veste_id": "", "explication": "x"},
                              GARDE_ROBE_VARIEE)
    verifier("mauvaise catégorie rejetée", False)
except fa.GeminiIndisponible as e:
    verifier("mauvaise catégorie rejetée", e.raison == "ids_invalides")

sel, expl, _m = fa.valider_reponse_gemini({"possible": True, "haut_id": "h4", "bas_id": "b1",
                                       "chaussures_id": "c3", "veste_id": "v1",
                                       "explication": "Sobre et soigné."}, GARDE_ROBE_VARIEE)
verifier("réponse valide acceptée (avec veste)", set(sel) == {"haut", "bas", "chaussures", "veste"})

sel, expl, _m = fa.valider_reponse_gemini({"possible": False, "haut_id": "", "bas_id": "",
                                       "chaussures_id": "", "veste_id": "",
                                       "explication": "Pas de chaussures de sport."}, GARDE_ROBE_VARIEE)
verifier("possible=false -> pas de tenue", sel is None and expl)

# 2. Classement des erreurs Gemini
for code, attendu in [(429, "quota"), (401, "cle_invalide"), (403, "cle_invalide"),
                      (503, "indisponible"), (404, "modele_introuvable"), (400, "requete_refusee")]:
    err = ge.ClientError(code, {"error": {"code": code, "message": "m", "status": "S"}}) if code < 500 \
        else ge.ServerError(code, {"error": {"code": code, "message": "m", "status": "S"}})
    verifier(f"erreur {code} -> {attendu}", fa.classer_erreur_gemini(err)[0] == attendu)


class ReadTimeout(Exception):
    pass


verifier("timeout -> delai", fa.classer_erreur_gemini(ReadTimeout("timed out"))[0] == "delai")

# 3. Endpoint : clé absente -> secours, 5 événements
fa.lire_garde_robe = lambda *_: [dict(x) for x in GARDE_ROBE_VARIEE]
for evt in fa.EVENEMENTS:
    code, corps = appeler(evt)
    ok = code == 200 and corps.get("source") == "secours" and \
        all(k in corps["tenue"] for k in ("haut", "bas", "chaussures")) and \
        all(corps["tenue"][k]["categorie"] == k for k in corps["tenue"])
    verifier(f"secours sans clé : {evt}", ok,
             " / ".join(f"{k}={p['nom']}" for k, p in corps.get("tenue", {}).items()))

code, corps = appeler("sport")
verifier("sport choisit des pièces sportives", code == 200 and corps["tenue"]["chaussures"]["nom"] == "baskets")
code, corps = appeler("formel")
verifier("formel choisit des pièces pro", code == 200 and corps["tenue"]["bas"]["nom"] == "pantalon tailleur")

# 4. Variété avec « precedent »
differentes = 0
for _ in range(10):
    _, c1 = appeler("sortie")
    ids = ",".join(p["id"] for p in c1["tenue"].values())
    _, c2 = appeler("sortie", ids)
    if {p["id"] for p in c2["tenue"].values()} != {p["id"] for p in c1["tenue"].values()}:
        differentes += 1
# Le secours garde une part de hasard : on exige une majorité de tenues différentes
verifier("autre tenue différente (sortie)", differentes >= 5, f"{differentes}/10")

# 5. Garde-robe actuelle (tout chic)
fa.lire_garde_robe = lambda *_: [dict(x) for x in GARDE_ROBE_ACTUELLE]
code, corps = appeler("universite")
verifier("garde-robe actuelle : université possible (secours)", code == 200)
code, corps = appeler("sport")
verifier("garde-robe actuelle : sport -> 422 honnête", code == 422 and corps["source"] == "secours",
         corps.get("message", ""))

# 6. Garde-robe incomplète / vide
fa.lire_garde_robe = lambda *_: [v("h1", "top", "haut", "chic"), v("b1", "jean", "bas", "casual")]
code, corps = appeler("sortie")
verifier("catégorie manquante -> 422 chaussures", code == 422 and corps["categorie_manquante"] == "chaussures")
fa.lire_garde_robe = lambda *_: []
code, corps = appeler("sortie")
verifier("garde-robe vide -> 422", code == 422)

# 7. Endpoint avec Gemini simulé
fa.lire_garde_robe = lambda *_: [dict(x) for x in GARDE_ROBE_VARIEE]
os.environ["GEMINI_API_KEY"] = "cle-factice-de-test"

fa.appeler_gemini = lambda e, vs, p: ({"possible": True, "haut_id": "h4", "bas_id": "b1",
                                       "chaussures_id": "c3", "veste_id": "v1",
                                       "explication": "Une tenue sobre."}, "modele-test", "gemini")
code, corps = appeler("formel")
verifier("Gemini simulé valide -> source gemini", code == 200 and corps["source"] == "gemini"
         and corps["modele"] == "modele-test" and "veste" in corps["tenue"]
         and corps["tenue"]["veste"]["photo"] == "v1.jpg")

fa.appeler_gemini = lambda e, vs, p: ({"possible": True, "haut_id": "ZZZ", "bas_id": "b1",
                                       "chaussures_id": "c3", "veste_id": "",
                                       "explication": "x"}, "modele-test", "gemini")
code, corps = appeler("formel")
verifier("Gemini id inventé -> secours", code == 200 and corps["source"] == "secours"
         and "modele" not in corps)


def gemini_quota(e, vs, p):
    raise fa.GeminiIndisponible("quota", "Quota Gemini dépassé.")


fa.appeler_gemini = gemini_quota
code, corps = appeler("soiree")
verifier("Gemini quota -> secours", code == 200 and corps["source"] == "secours"
         and corps["raison_secours"] == "Quota Gemini dépassé.")

fa.appeler_gemini = lambda e, vs, p: ({"possible": False, "haut_id": "", "bas_id": "",
                                       "chaussures_id": "", "veste_id": "",
                                       "explication": "Il manque des chaussures adaptées."}, "m", "gemini")
code, corps = appeler("sport")
verifier("Gemini possible=false -> 422 avec explication", code == 422 and corps["source"] == "gemini"
         and corps["explication"])

os.environ.pop("GEMINI_API_KEY", None)


# 9. Fiches visuelles (vision)
fiche = fa.nettoyer_fiche({"type_precis": "jean", "categorie_detectee": "pantalon", "couleur_detectee": "Turquoise",
                           "formalite": 9, "adaptation": {"mariage": 7, "sport": -2}})
verifier("fiche nettoyée (bornes, couleur, catégorie)", fiche["formalite"] == 5 and fiche["couleur_detectee"] == "autre"
         and fiche["categorie_detectee"] == "autre" and fiche["adaptation"]["soiree"] == 3
         and "mariage" not in fiche["adaptation"]
         and fiche["adaptation"]["sport"] == 0 and fiche["adaptation"]["universite"] == 1)

def avec_fiche(item, **adapt):
    x = dict(item); x["analyse"] = {"type_precis": item["nom"], "formalite": 2,
                                    "adaptation": {e: adapt.get(e, 1) for e in fa.EVENEMENTS}}
    return x

os.environ.pop("GEMINI_API_KEY", None)
fa.appeler_gemini = APPEL_GEMINI_ORIGINAL
fa.lire_garde_robe = lambda *_: [avec_fiche(v("h1", "top fourrure", "haut", "chic"), soiree=3, formel=2, sortie=3),
                              avec_fiche(v("b1", "jean évasé", "bas", "chic", "bleu"), soiree=2, formel=0, sortie=3),
                              avec_fiche(v("c1", "escarpins léopard", "chaussures", "chic"), soiree=3, formel=2, sortie=3, sport=0)]
code, corps = appeler("formel")
verifier("secours + fiche : jean refusé en formel", code == 422 and corps["categorie_manquante"] == "bas", corps.get("message", ""))
code, corps = appeler("sortie")
verifier("secours + fiche : sortie possible", code == 200)

os.environ["GEMINI_API_KEY"] = "cle-factice-de-test"
fa.appeler_gemini = lambda e, vs, p: ({"possible": False, "haut_id": "", "bas_id": "", "chaussures_id": "", "veste_id": "",
                                       "explication": "Un jean ne convient pas à un rendez-vous formel.",
                                       "manque": "un pantalon habillé ou une robe"}, "m", "gemini")
code, corps = appeler("formel")
verifier("refus Gemini -> 422 avec « manque »", code == 422 and corps.get("manque") == "un pantalon habillé ou une robe")
os.environ.pop("GEMINI_API_KEY", None)

# 9 bis. Renommage des événements : anciennes valeurs encore acceptées
fa.appeler_gemini = APPEL_GEMINI_ORIGINAL
fa.lire_garde_robe = lambda *_: [dict(x) for x in GARDE_ROBE_VARIEE]
verifier("événements : soiree et formel, plus mariage ni entretien",
         list(fa.EVENEMENTS) == ["universite", "soiree", "formel", "sport", "sortie"])
code, corps = appeler("mariage")
verifier("ancien « mariage » accepté -> soiree", code == 200 and corps["evenement"] == "soiree")
code, corps = appeler("entretien")
verifier("ancien « entretien » accepté -> formel", code == 200 and corps["evenement"] == "formel")

ANCIENNE_FICHE = {"type_precis": "robe satin", "formalite": 4,
                  "adaptation": {"universite": 1, "mariage": 3, "entretien": 1, "sport": 0, "sortie": 2}}
ancien = dict(v("h9", "robe satin", "haut", "chic"), analyse=ANCIENNE_FICHE)
verifier("ancienne fiche : soiree <- mariage, formel <- entretien",
         fa.score_style(ancien, "soiree") == 3 and fa.score_style(ancien, "formel") == 1)
lue = fa.lire_fiche({"ia_type": "chemise", "ia_adaptation": json.dumps({"mariage": 2, "entretien": 3})})
verifier("ancienne fiche relue (Table) : nouvelles clés",
         lue["adaptation"] == {"soiree": 2, "formel": 3})
verifier("style déduit d'une ancienne fiche (entretien) -> professionnel",
         fa.style_depuis_fiche({"formalite": 3, "adaptation": {"entretien": 2}}) == "professionnel")
nouvelle = dict(v("h8", "top", "haut", "chic"),
                analyse={"adaptation": {"soiree": 1, "mariage": 3}})
verifier("nouvelle clé prioritaire sur l'ancienne", fa.score_style(nouvelle, "soiree") == 1)


# 10. Style automatique, validation des ajouts, pré-analyse signée
PHOTO = "0477c5b9-45c6-41d1-967f-9b225aae663a.jpg"
base = {"nom": "Jean", "categorie": "bas", "couleur": "bleu", "style": "", "photo": PHOTO}
err, val = fa.valider_nouveau_vetement(dict(base))
verifier("style vide -> auto", err is None and val["style"] == "auto")
for champ, valeur in [("categorie", "chapeau"), ("couleur", "fluo"), ("style", "punk"),
                      ("photo", "../secret.jpg"), ("nom", "x" * 61), ("nom", "  ")]:
    err, _ = fa.valider_nouveau_vetement(dict(base, **{champ: valeur}))
    verifier(f"ajout refusé si {champ} = {valeur[:12]!r}", err is not None, err or "")

f = fa.nettoyer_fiche({"type_precis": "robe", "formalite": 5, "style_suggere": "bizarre"})
verifier("style suggéré invalide -> déduit (chic)", f["style_suggere"] == "chic")


class FauxBlob:
    def __init__(self, donnees):
        self.donnees = donnees

    def get_blob_properties(self):
        class P: size = len(self.donnees)
        return P()

    def download_blob(self):
        d = self.donnees
        class D:
            def readall(self_inner): return d
        return D()


class FauxService:
    def __init__(self, donnees):
        self.donnees = donnees

    def get_blob_client(self, container, blob):
        return FauxBlob(self.donnees)


import hashlib  # noqa: E402
os.environ["GEMINI_API_KEY"] = "cle-factice-de-test"
image = b"image-de-test"
fiche = fa.nettoyer_fiche({"type_precis": "jean droit", "categorie_detectee": "bas", "couleur_detectee": "bleu",
                           "formalite": 2, "style_suggere": "casual", "adaptation": {}})
sig = fa.signer_pre_analyse(hashlib.sha256(image).hexdigest(), fiche, "m")
verifier("pré-analyse signée acceptée", fa.pre_analyse_valide(fiche, "m", sig, FauxService(image), PHOTO) is not None)
falsifiee = dict(fiche, formalite=5)
verifier("fiche modifiée par le client rejetée", fa.pre_analyse_valide(falsifiee, "m", sig, FauxService(image), PHOTO) is None)
verifier("signature pour une autre photo rejetée", fa.pre_analyse_valide(fiche, "m", sig, FauxService(b"autre"), PHOTO) is None)
verifier("sans signature -> ignorée", fa.pre_analyse_valide(fiche, "m", None, FauxService(image), PHOTO) is None)
os.environ.pop("GEMINI_API_KEY", None)


# 11. Trois candidates notées (stylisme)
def cand(h, b, c, note, veste=""):
    return {"haut_id": h, "bas_id": b, "chaussures_id": c, "veste_id": veste,
            "note_style": note, "explication": f"note {note}"}

choix = fa.choisir_candidates({"possible": True, "explication": "", "manque": "",
                               "candidates": [cand("h2", "b2", "c2", 6), cand("h1", "b1", "c1", 9, "v1"),
                                              cand("ZZZ", "b1", "c1", 10)]}, GARDE_ROBE_VARIEE)
verifier("meilleure note choisie, id inventé écarté",
         choix["note"] == 9 and choix["selection"]["haut"]["id"] == "h1" and len(choix["alternatives"]) == 1)

choix = fa.choisir_candidates({"possible": True, "explication": "", "manque": "",
                               "candidates": [cand("h1", "b1", "c1", 9), cand("h2", "b2", "c2", 7)]},
                              GARDE_ROBE_VARIEE, precedents=["h1", "b1", "c1"])
verifier("tenue précédente évitée même si mieux notée", choix["selection"]["haut"]["id"] == "h2")

try:
    fa.choisir_candidates({"possible": True, "explication": "x", "manque": "",
                           "candidates": [cand("ZZZ", "b1", "c1", 9)]}, GARDE_ROBE_VARIEE)
    verifier("toutes candidates inventées -> secours", False)
except fa.GeminiIndisponible as e:
    verifier("toutes candidates inventées -> secours", e.raison == "ids_invalides")

choix = fa.choisir_candidates({"possible": False, "candidates": [], "explication": "Rien de formel.",
                               "manque": "un costume"}, GARDE_ROBE_VARIEE)
verifier("refus avec candidates vides", choix["selection"] is None and choix["manque"] == "un costume")

fiche = fa.nettoyer_fiche({"type_precis": "jean", "silhouette": "Evasee", "volume": "XXL",
                           "piece_forte": "oui", "saison": "hiver"})
verifier("fiche v2 nettoyée", fiche["silhouette"] == "evasee" and fiche["volume"] == "moyen"
         and fiche["piece_forte"] is False and fiche["saison"] == "hiver")


# 12. Explications dégénérées (bug réel « harmonieuseuseuse… »)
REEL = ("Joli contraste de volumes entre le pull cache-cœur ajusté en maille beige et le jean large "
        "décontracté, complété par des baskets pour une palette harmonieuse" + "use" * 60)
choix = fa.choisir_candidates({"possible": True, "explication": "", "manque": "",
                               "candidates": [dict(cand("h1", "b1", "c1", 9), explication=REEL)]}, GARDE_ROBE_VARIEE)
verifier("boucle détectée -> tenue gardée, explication générique propre",
         choix["selection"] is not None and "useuse" not in choix["explication"]
         and choix["explication"].startswith("Tenue composée par Gemini") and len(choix["explication"]) <= 300,
         choix["explication"])
texte = fa.nettoyer_texte("Équilibre parfait entre maille ajustée et jean large. Palette chaude" + "eu" * 80)
verifier("boucle après une phrase complète -> phrase gardée",
         texte == "Équilibre parfait entre maille ajustée et jean large.", texte)
long_ok = "Manteau structuré sur une maille fine, jean évasé et baskets claires. " * 8
verifier("texte trop long coupé à une phrase complète", len(fa.nettoyer_texte(long_ok)) <= 300
         and fa.nettoyer_texte(long_ok).endswith("."))
normal = "Layering réussi : manteau ceinturé sur un pull cache-cœur, jean évasé, baskets claires."
verifier("texte normal inchangé", fa.nettoyer_texte(normal) == normal)


# 13. Détourage des photos (fond uni -> transparent)
import io  # noqa: E402
import random  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402


def image_test(fond, complexe=False):
    im = Image.new("RGB", (300, 400), fond)
    d = ImageDraw.Draw(im)
    d.rectangle([80, 80, 220, 350], fill=(40, 60, 120))
    if complexe:
        px = im.load()
        for x in range(300):
            for y in range(400):
                if not (80 <= x <= 220 and 80 <= y <= 350):
                    px[x, y] = (random.randint(0, 255), random.randint(0, 255), random.randint(0, 255))
    tampon = io.BytesIO()
    im.save(tampon, "JPEG", quality=92)
    return tampon.getvalue()


for nom_fond, fond in [("blanc", (255, 255, 255)), ("gris", (226, 226, 226))]:
    png = fa.detourer(image_test(fond))
    ok = png is not None
    if ok:
        r = Image.open(io.BytesIO(png))
        alpha = r.getchannel("A")
        ok = r.mode == "RGBA" and alpha.getpixel((1, 1)) == 0             and alpha.getpixel((r.size[0] // 2, r.size[1] // 2)) == 255 and r.size[0] < 300
    verifier(f"détourage fond {nom_fond} : fond transparent, vêtement gardé, rognage", ok)

verifier("fond complexe -> pas de détourage", fa.detourer(image_test((0, 0, 0), complexe=True)) is None)
verifier("nom du PNG détouré", fa.nom_photo_detouree("abc.jpg") == "abc-detoure.png")

# 8. Événement invalide
code, corps = appeler("plage")
verifier("événement invalide -> 400", code == 400)

echecs = [n for n, ok in resultats if not ok]
print(f"\n{len(resultats) - len(echecs)}/{len(resultats)} tests réussis")
sys.exit(1 if echecs else 0)
