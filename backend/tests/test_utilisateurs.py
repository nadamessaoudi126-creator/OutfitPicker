"""Tests hors ligne : une garde-robe par utilisateur + table « utilisateurs ».

Aucun appel réseau : Table et Blob Storage sont remplacés par des faux en mémoire.
Lancer : python backend/tests/test_utilisateurs.py
"""
import json
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.pop("GEMINI_API_KEY", None)
os.environ["OUTFITPICKER_STORAGE_CONNECTION"] = "faux"

import azure.functions as func  # noqa: E402
from azure.core.exceptions import ResourceNotFoundError  # noqa: E402
import function_app as fa  # noqa: E402

resultats = []


def verifier(nom, condition, detail=""):
    resultats.append((nom, bool(condition)))
    print(("OK  " if condition else "ECHEC ") + nom + (f"  [{detail}]" if detail else ""))


# ---------- Faux stockage en mémoire ----------

TABLES = {}


class FausseTable:
    def __init__(self, nom):
        self.lignes = TABLES.setdefault(nom, {})

    def query_entities(self, query_filter, parameters=None):
        assert query_filter == "PartitionKey eq @proprietaire", query_filter
        pk = parameters["proprietaire"]
        return [dict(e) for (p, _), e in self.lignes.items() if p == pk]

    def get_entity(self, partition_key, row_key):
        try:
            return dict(self.lignes[(partition_key, row_key)])
        except KeyError:
            raise ResourceNotFoundError("absent")

    def create_entity(self, entity):
        self.lignes[(entity["PartitionKey"], entity["RowKey"])] = dict(entity)

    def upsert_entity(self, entity, mode="merge"):
        self.lignes[(entity["PartitionKey"], entity["RowKey"])] = dict(entity)

    def update_entity(self, entity, mode="merge"):
        cle = (entity["PartitionKey"], entity["RowKey"])
        if cle not in self.lignes:
            raise ResourceNotFoundError("absent")
        self.lignes[cle].update(entity)

    def delete_entity(self, partition_key, row_key):
        self.lignes.pop((partition_key, row_key), None)


class FauxServiceTable:
    @classmethod
    def from_connection_string(cls, _):
        return cls()

    def get_table_client(self, table_name):
        return FausseTable(table_name)

    def create_table_if_not_exists(self, table_name):
        return FausseTable(table_name)


BLOBS_SUPPRIMES = []
BLOBS_ENVOYES = []


class FauxBlob:
    def __init__(self, nom):
        self.nom = nom

    def upload_blob(self, donnees, overwrite=False, **_):
        BLOBS_ENVOYES.append(self.nom)

    def download_blob(self):
        class Flux:
            def readall(self_inner):
                return b"image"
        return Flux()

    def delete_blob(self):
        BLOBS_SUPPRIMES.append(self.nom)

    def get_blob_properties(self):
        raise ResourceNotFoundError("absent")


class FauxServiceBlob:
    @classmethod
    def from_connection_string(cls, _):
        return cls()

    def get_blob_client(self, container, blob):
        return FauxBlob(blob)


fa.TableServiceClient = FauxServiceTable
fa.BlobServiceClient = FauxServiceBlob

A = "nada.messaoudi@uir.ac.ma"
B = "autre.etudiant@uir.ac.ma"


def requete(methode, url, utilisateur=None, corps=None, route_params=None, params=None):
    entetes = {}
    if utilisateur is not None:
        entetes["X-OutfitPicker-Utilisateur"] = utilisateur
    return func.HttpRequest(
        methode, url, headers=entetes, params=params or {},
        route_params=route_params or {},
        body=json.dumps(corps).encode() if corps is not None else b""
    )


def ajouter(utilisateur, nom, categorie="haut", photo=None):
    if photo is None:
        photo = f"{fa.dossier_utilisateur(utilisateur.strip().lower())}/{uuid.uuid4()}.jpg"
    corps = {"nom": nom, "categorie": categorie, "couleur": "noir",
             "style": "chic", "photo": photo}
    rep = fa.ajouter_vetement(requete("POST", "/api/ajouter-vetement", utilisateur, corps))
    return rep.status_code, (json.loads(rep.get_body()) if rep.status_code == 201 else {})


def lister(utilisateur):
    rep = fa.liste_vetements(requete("GET", "/api/liste-vetements", utilisateur))
    corps = rep.get_body()
    return rep.status_code, (json.loads(corps) if rep.status_code == 200 else corps)


# 1. Sans utilisateur valide -> 401 partout
for entete in (None, "", "pas-un-email", "a'b@x.com", "x@y.com' or PartitionKey ne '"):
    code, _ = lister(entete)
    verifier(f"liste sans utilisateur valide ({entete!r}) -> 401", code == 401, code)

verifier("ajout sans utilisateur -> 401", ajouter(None, "chemise", photo=f"{uuid.uuid4()}.jpg")[0] == 401)
verifier("suggestion sans utilisateur -> 401",
         fa.suggestion_tenue(requete("GET", "/api/suggestion-tenue",
                                     params={"evenement": "universite"})).status_code == 401)
verifier("suppression sans utilisateur -> 401",
         fa.supprimer_vetement(requete("DELETE", "/x", route_params={"id": str(uuid.uuid4())})).status_code == 401)
verifier("analyse photo sans utilisateur -> 401",
         fa.analyser_photo(requete("POST", "/api/analyser-photo")).status_code == 401)
verifier("upload sans utilisateur -> 401",
         fa.upload_vetement(requete("POST", "/api/upload-vetement")).status_code == 401)

# 2. Chaque utilisateur ne voit que SA garde-robe
code_a, ajout_a = ajouter(A, "chemise de Nada")
code_b, ajout_b = ajouter(B, "pull de B")
verifier("ajout A -> 201", code_a == 201, code_a)
verifier("ajout B -> 201", code_b == 201, code_b)
verifier("ajout rangé dans la partition de A",
         (A, ajout_a["id"]) in TABLES["vetements"])

code, liste_a = lister(A)
verifier("A voit uniquement ses vêtements", code == 200 and [v["nom"] for v in liste_a] == ["chemise de Nada"], liste_a)
code, liste_b = lister(B)
verifier("B voit uniquement ses vêtements", code == 200 and [v["nom"] for v in liste_b] == ["pull de B"], liste_b)
code, liste_maj = lister("NADA.Messaoudi@UIR.ac.ma ")
verifier("email insensible à la casse et aux espaces", code == 200 and len(liste_maj) == 1)

# 2 bis. Photos rangées dans un dossier par utilisateur
DOSSIER_A = fa.dossier_utilisateur(A)
DOSSIER_B = fa.dossier_utilisateur(B)
verifier("dossiers différents par utilisateur", DOSSIER_A != DOSSIER_B)
verifier("l'email n'apparaît pas dans le dossier", "@" not in DOSSIER_A and "nada" not in DOSSIER_A, DOSSIER_A)
verifier("dossier stable", DOSSIER_A == fa.dossier_utilisateur(A))

class FauxFichier:
    filename = "photo.JPG"
    def read(self, *_):
        return b"image"

class RequeteUpload:
    def __init__(self, utilisateur):
        self.headers = {"X-OutfitPicker-Utilisateur": utilisateur}
        self.files = {"photo": FauxFichier()}

rep = fa.upload_vetement(RequeteUpload(A))
nom_envoye = json.loads(rep.get_body())["filename"]
verifier("upload -> 201", rep.status_code == 201, rep.status_code)
verifier("photo envoyée dans le dossier de A", nom_envoye.startswith(DOSSIER_A + "/") and BLOBS_ENVOYES[-1] == nom_envoye, nom_envoye)

code, _ = ajouter(A, "volée", photo=f"{DOSSIER_B}/{uuid.uuid4()}.jpg")
verifier("A ne peut pas utiliser une photo du dossier de B -> 400", code == 400, code)
code, _ = ajouter(A, "à la racine", photo=f"{uuid.uuid4()}.jpg")
verifier("nouvel ajout hors dossier -> 400", code == 400, code)
code, _ = ajouter(A, "chemin bizarre", photo=f"{DOSSIER_A}/../{uuid.uuid4()}.jpg")
verifier("chemin avec .. -> 400", code == 400, code)
code, ajout_photo = ajouter(A, "avec sa photo", photo=nom_envoye)
verifier("A ajoute un vêtement avec sa photo -> 201", code == 201, code)
fa.supprimer_vetement(requete("DELETE", "/x", A, route_params={"id": ajout_photo["id"]}))
verifier("suppression : photo du dossier supprimée", nom_envoye in BLOBS_SUPPRIMES)

def photo(route_params, fonction):
    return fonction(requete("GET", "/api/photo", route_params=route_params)).status_code

identifiant = str(uuid.uuid4())
verifier("photo ancienne (racine) -> 200", photo({"filename": f"{identifiant}.jpg"}, fa.afficher_photo) == 200)
verifier("photo dans un dossier -> 200",
         photo({"dossier": DOSSIER_A, "filename": f"{identifiant}.jpg"}, fa.afficher_photo_dossier) == 200)
verifier("photo détourée dans un dossier -> 200",
         photo({"dossier": DOSSIER_A, "filename": f"{identifiant}-detoure.png"}, fa.afficher_photo_dossier) == 200)
verifier("dossier invalide -> 400",
         photo({"dossier": "autre-chose", "filename": f"{identifiant}.jpg"}, fa.afficher_photo_dossier) == 400)
verifier("extension interdite -> 400",
         photo({"dossier": DOSSIER_A, "filename": "x.exe"}, fa.afficher_photo_dossier) == 400)
verifier("nom détouré conserve le dossier",
         fa.nom_photo_detouree(f"{DOSSIER_A}/{identifiant}.jpg") == f"{DOSSIER_A}/{identifiant}-detoure.png")

# 3. A ne peut pas supprimer le vêtement de B
rep = fa.supprimer_vetement(requete("DELETE", "/x", A, route_params={"id": ajout_b["id"]}))
verifier("A supprime le vêtement de B -> 404", rep.status_code == 404, rep.status_code)
verifier("le vêtement de B existe toujours", (B, ajout_b["id"]) in TABLES["vetements"])

rep = fa.supprimer_vetement(requete("DELETE", "/x", A, route_params={"id": ajout_a["id"]}))
verifier("A supprime son vêtement -> 200", rep.status_code == 200, rep.status_code)
verifier("vêtement de A supprimé", (A, ajout_a["id"]) not in TABLES["vetements"])

# 4. La suggestion lit la garde-robe de l'utilisateur
lus = []
original = fa.lire_garde_robe
fa.lire_garde_robe = lambda proprietaire: lus.append(proprietaire) or []
fa.suggestion_tenue(requete("GET", "/api/suggestion-tenue", B, params={"evenement": "universite"}))
fa.lire_garde_robe = original
verifier("suggestion lit la garde-robe de B", lus == [B], lus)

# 5. Table « utilisateurs »
OID = "0f8fad5b-d9cb-469f-a165-70867728950e"
rep = fa.enregistrer_utilisateur(requete("POST", "/api/enregistrer-utilisateur", A,
                                         {"nom": "Nada Messaoudi", "id": OID}))
corps = json.loads(rep.get_body())
ligne = TABLES["utilisateurs"][("utilisateurs", A)]
verifier("1re connexion enregistrée", rep.status_code == 200 and corps["nb_visites"] == 1, corps)
verifier("id Entra et nom stockés", ligne["id_entra"] == OID and ligne["nom"] == "Nada Messaoudi", ligne)

rep = fa.enregistrer_utilisateur(requete("POST", "/api/enregistrer-utilisateur", A,
                                         {"nom": "", "id": "pas-un-id"}))
ligne = TABLES["utilisateurs"][("utilisateurs", A)]
verifier("2e visite comptée", ligne["nb_visites"] == 2, ligne)
verifier("id et nom conservés si absents/invalides", ligne["id_entra"] == OID and ligne["nom"] == "Nada Messaoudi")
verifier("première connexion conservée", ligne["premiere_connexion"] <= ligne["derniere_connexion"])
verifier("enregistrement sans utilisateur -> 401",
         fa.enregistrer_utilisateur(requete("POST", "/x", None, {})).status_code == 401)

reussis = sum(1 for _, ok in resultats if ok)
print(f"\n{reussis}/{len(resultats)} tests réussis")
sys.exit(0 if reussis == len(resultats) else 1)
