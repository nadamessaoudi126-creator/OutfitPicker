"""Déplace les vêtements de l'ancienne garde-robe commune vers un compte.

Avant : tous les vêtements avaient PartitionKey = "garde-robe".
Après : chaque utilisateur a sa partition (son email Microsoft en minuscules).

Utilisation (depuis le dossier backend) :
    python migrer_garde_robe.py nada.messaoudi@uir.ac.ma
        -> COPIE les vêtements vers ce compte (rien n'est supprimé)
    python migrer_garde_robe.py nada.messaoudi@uir.ac.ma --supprimer-ancien
        -> copie, vérifie, puis supprime les anciennes lignes "garde-robe"

Les photos (Blob Storage) ne bougent pas : seules les lignes de la Table changent.
La chaîne de connexion est lue dans la variable d'environnement
OUTFITPICKER_STORAGE_CONNECTION ou dans local.settings.json. Elle n'est jamais affichée.
"""
import json
import os
import re
import sys

from azure.data.tables import TableServiceClient, UpdateMode

ANCIENNE_PARTITION = "garde-robe"
MOTIF_EMAIL = re.compile(
    r"^[a-z0-9._%+\-]{1,64}@[a-z0-9\-]+(\.[a-z0-9\-]+)*\.[a-z]{2,24}$"
)


def chaine_connexion():
    valeur = os.environ.get("OUTFITPICKER_STORAGE_CONNECTION", "").strip()
    if valeur:
        return valeur
    chemin = os.path.join(os.path.dirname(os.path.abspath(__file__)), "local.settings.json")
    try:
        with open(chemin, encoding="utf-8-sig") as fichier:
            valeur = json.load(fichier).get("Values", {}).get("OUTFITPICKER_STORAGE_CONNECTION", "")
    except (OSError, ValueError):
        valeur = ""
    if not valeur.strip():
        sys.exit("OUTFITPICKER_STORAGE_CONNECTION introuvable (variable d'environnement ou local.settings.json).")
    return valeur.strip()


def main():
    arguments = [a for a in sys.argv[1:] if not a.startswith("--")]
    supprimer = "--supprimer-ancien" in sys.argv[1:]

    if len(arguments) != 1:
        sys.exit(__doc__)

    cible = arguments[0].strip().lower()
    if not MOTIF_EMAIL.match(cible):
        sys.exit(f"Email invalide : {cible}")

    table = TableServiceClient.from_connection_string(chaine_connexion()) \
        .get_table_client(table_name="vetements")

    anciens = list(table.query_entities(
        query_filter="PartitionKey eq @pk", parameters={"pk": ANCIENNE_PARTITION}
    ))
    print(f"{len(anciens)} vêtement(s) dans l'ancienne garde-robe commune.")

    if not anciens:
        print("Rien à déplacer.")
        return

    for entite in anciens:
        copie = dict(entite)
        copie["PartitionKey"] = cible
        table.upsert_entity(entity=copie, mode=UpdateMode.REPLACE)
        print(f"  copié : {entite.get('nom', '')} ({entite['RowKey']})")

    copies = {
        e["RowKey"] for e in table.query_entities(
            query_filter="PartitionKey eq @pk", parameters={"pk": cible}
        )
    }
    manquants = [e["RowKey"] for e in anciens if e["RowKey"] not in copies]
    if manquants:
        sys.exit(f"ATTENTION : {len(manquants)} vêtement(s) non copiés, rien n'a été supprimé.")

    print(f"OK : les {len(anciens)} vêtement(s) sont maintenant dans le compte {cible}.")

    if supprimer:
        for entite in anciens:
            table.delete_entity(partition_key=ANCIENNE_PARTITION, row_key=entite["RowKey"])
        print("Anciennes lignes « garde-robe » supprimées.")
    else:
        print("Les anciennes lignes « garde-robe » sont gardées (invisibles dans le site).")


if __name__ == "__main__":
    main()
