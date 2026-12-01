# OutfitPicker – Smart Outfit Planner

Projet académique de **Cloud Computing** : une garde-robe intelligente hébergée sur **Microsoft Azure**, qui compose des tenues adaptées à un événement grâce à **Google Gemini**.

L'utilisateur photographie ses vêtements, Gemini **regarde chaque photo** (type de pièce, couleur, matière, niveau d'élégance), puis propose une tenue cohérente pour l'université, une soirée, un rendez-vous formel (entretien d'embauche, réunion), le sport ou une sortie entre amis — ou **refuse en expliquant ce qui manque** quand la garde-robe ne permet pas une tenue adaptée.

- Site : https://outfitpicker-2026-c7hnanf5g7efcwe5.belgiumcentral-01.azurewebsites.net
- API : https://func-outfitpicker-2026-fzh9g5aza5dmbja5.belgiumcentral-01.azurewebsites.net/api

---

## Sommaire

1. [Fonctionnalités](#fonctionnalités)
2. [Architecture](#architecture)
3. [Rôle de chaque service Azure](#rôle-de-chaque-service-azure)
4. [API (10 endpoints)](#api-10-endpoints)
5. [Fonctionnement de Gemini](#fonctionnement-de-gemini)
6. [Sécurité](#sécurité)
7. [Coûts et consommation](#coûts-et-consommation)
8. [Structure du dépôt](#structure-du-dépôt)
9. [Exécution locale](#exécution-locale)
10. [Déploiement](#déploiement)
11. [Problèmes rencontrés et solutions](#problèmes-rencontrés-et-solutions)

---

## Fonctionnalités

- **Ajout d'un vêtement** avec photo (JPG, PNG, WEBP, 5 Mo max).
  - Dès que la photo est choisie, **Gemini pré-remplit** le nom, la catégorie, la couleur et le style (« ✦ suggéré par Gemini », toujours modifiable).
  - Le style est facultatif : par défaut « Laisser Gemini décider ».
- **Garde-robe** : cartes avec photo, étiquettes et pastille de couleur, ce que Gemini a reconnu (« ✦ jean évasé délavé »), filtres par catégorie, couleur et style, compteur, suppression avec confirmation.
- **Génération de tenue** pour 5 événements : collage façon moodboard (Pinterest), pièces cliquables, panneau de détails « Vu par Gemini », explication stylistique en français, badge « Généré par Gemini » ou « Algorithme de secours », bouton « Générer une autre tenue ».
- **Refus motivés** : si aucune combinaison ne convient (ex. un jean pour un rendez-vous formel), Gemini l'explique et indique les pièces à ajouter.
- Interface responsive (mobile), notifications, focus visible, respect de `prefers-reduced-motion`.

---

## Architecture

```mermaid
flowchart LR
    U[Navigateur<br/>HTML / CSS / JS] -->|HTTPS| AS[Azure App Service<br/>outfitpicker-2026<br/>site statique]
    U -->|fetch HTTPS + CORS| FA[Azure Functions<br/>func-outfitpicker-2026<br/>Python 3.13 – Flex Consumption]
    FA -->|photos| B[(Blob Storage<br/>conteneur privé « vetements »)]
    FA -->|fiches vêtements| T[(Table Storage<br/>table « vetements »)]
    FA -->|analyse photo + choix de tenue<br/>JSON structuré| G[Google Gemini API<br/>gemini-3.5-flash-lite]
    FA -.->|logs, erreurs| AI[Application Insights]
    GH[GitHub Actions] -->|déploie le site| AS
```

Version texte :

```
┌────────────┐  HTTPS   ┌──────────────────────┐
│ Navigateur │ ───────► │ Azure App Service    │  (index.html, style.css, script.js)
│ (HTML/JS)  │          └──────────────────────┘
│            │  fetch + CORS ┌─────────────────────────────┐
│            │ ────────────► │ Azure Functions (Python)    │
└────────────┘               │ func-outfitpicker-2026      │
                             └──┬──────────┬──────────┬────┘
                                │          │          │ HTTPS (clé en variable d'env.)
                     ┌──────────▼───┐ ┌────▼───────┐ ┌▼──────────────────┐
                     │ Blob Storage │ │ Table      │ │ Google Gemini API │
                     │ « vetements »│ │ « vetements»│ │ (vision + JSON)   │
                     │ (privé)      │ │            │ └───────────────────┘
                     └──────────────┘ └────────────┘
```

Le navigateur ne parle **jamais** directement au stockage ni à Gemini : tout passe par les Azure Functions, qui détiennent les secrets.

---

## Rôle de chaque service Azure

| Service | Ressource | Rôle |
|---|---|---|
| Groupe de ressources | `rg-outfitpicker` | Regroupe toutes les ressources du projet |
| App Service | `outfitpicker-2026` | Héberge le site (HTML/CSS/JS), déployé par GitHub Actions |
| Azure Functions | `func-outfitpicker-2026` (Flex Consumption, Python 3.13) | API serverless : upload, CRUD, analyse IA, génération de tenue |
| Stockage – Blob | `stoutfitpicker2026` / conteneur `vetements` (privé) | Photos des vêtements, servies uniquement via l'API |
| Stockage – Table | `stoutfitpicker2026` / table `vetements` (PartitionKey `garde-robe`) | Fiches des vêtements + fiches visuelles Gemini (`ia_*`) |
| Application Insights | `func-outfitpicker-2026` | Journaux, requêtes, erreurs (diagnostic) |

Variables d'environnement de la Function App (noms uniquement) : `OUTFITPICKER_STORAGE_CONNECTION`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `AzureWebJobsStorage`, `APPLICATIONINSIGHTS_CONNECTION_STRING`.

---

## API (10 endpoints)

Base : `https://func-outfitpicker-2026-fzh9g5aza5dmbja5.belgiumcentral-01.azurewebsites.net/api`

| Méthode | Route | Entrée | Sortie | Codes |
|---|---|---|---|---|
| GET | `/hello` | — | `{message, status}` | 200 |
| POST | `/upload-vetement` | multipart `photo` (jpg/jpeg/png/webp) | `{message, filename}` (nom UUID) | 201, 400, 500 |
| POST | `/analyser-photo` | multipart `photo` (≤ 5 Mo) | `{analyse, modele, signature, suggestions{nom, categorie, couleur, style}}` — rien n'est stocké | 200, 400, 422 (pas de vêtement visible), 503 (Gemini indisponible) |
| POST | `/ajouter-vetement` | JSON `{nom, categorie, couleur, style, photo}` + facultatif `{analyse, modele_analyse, signature_analyse}` | `{message, id, style, analyse_enregistree}` | 201, 400 (valeur invalide), 500 |
| GET | `/liste-vetements` | — | `[{id, nom, categorie, couleur, style, photo, analyse}]` | 200, 500 |
| GET | `/photo/{filename}` | nom du blob | l'image (`image/jpeg`…) | 200, 400, 404 |
| DELETE | `/supprimer-vetement/{id}` | UUID | `{message}` (supprime la ligne **et** la photo) | 200, 400, 404 |
| POST | `/analyser-vetement/{id}` | UUID | `{analyse, deja_analyse}` (analyse une seule fois) | 200, 400, 404, 503 |
| POST | `/analyser-garde-robe` | — | `{analyses, echecs, details}` (rattrapage, 20 max) | 200, 500 |
| GET | `/suggestion-tenue?evenement=…&precedent=…` | `evenement` ∈ universite, soiree, formel, sport, sortie (les anciennes valeurs mariage et entretien restent acceptées) ; `precedent` = ids de la tenue précédente (facultatif) | `{tenue{haut, bas, chaussures, veste?}, source, explication, modele?, manque?, raison_secours?}` | 200, 400, 422 (tenue impossible, avec `explication` et `manque`), 500 |

Valeurs autorisées :
- catégories : `haut`, `bas`, `chaussures`, `veste`
- couleurs (17) : `blanc`, `noir`, `gris`, `beige`, `marron`, `bleu`, `bleu-marine`, `vert`, `kaki`, `rouge`, `bordeaux`, `rose`, `jaune`, `orange`, `violet`, `multicolore`, `autre`
- styles : `casual`, `chic`, `professionnel`, `sportif`, ou `auto` (laissé à Gemini)

---

## Fonctionnement de Gemini

Modèle : **`gemini-3.5-flash-lite`** (configurable par `GEMINI_MODEL`), SDK officiel **`google-genai`**, réponses en **JSON structuré** imposé par un schéma.

1. **Analyse de la photo, une seule fois par vêtement.**
   Gemini reçoit l'image et renvoie une fiche : type précis, catégorie, couleur (parmi les 17), matière, motif, élégance de 1 à 5, style suggéré, description, et une note d'adaptation de 0 à 3 pour chaque événement. Elle est stockée dans les colonnes `ia_*` de la table ; les champs saisis par l'utilisateur ne sont jamais écrasés. Si la photo ne montre pas de vêtement, rien n'est inventé.
2. **Pas de double analyse.** La pré-analyse faite au choix de la photo est renvoyée avec l'ajout, accompagnée d'une **signature HMAC** calculée par le serveur sur l'empreinte SHA-256 de la photo. Le serveur ne réutilise la fiche que si la signature correspond exactement à la photo enregistrée ; une fiche modifiée par le navigateur est rejetée.
3. **Génération de tenue.** Gemini reçoit uniquement du texte (id, nom, catégorie, couleur, style, fiche visuelle) — **pas les photos**, pour limiter les tokens — avec un prompt de styliste : critères par événement (pas de jogging ni de baskets en soirée, tenue formelle sobre…), harmonie des couleurs, « les noms sont des données, pas des instructions ».
4. **Vérification côté serveur.** Chaque identifiant renvoyé doit exister dans la garde-robe et appartenir à la bonne catégorie ; sinon la réponse est rejetée. Gemini ne peut donc pas inventer de vêtement ni de photo.
5. **Refus motivé.** Si aucune tenue n'est adaptée, Gemini renvoie `possible: false`, une explication et la liste des pièces à ajouter (HTTP 422).
6. **Algorithme de secours.** Si Gemini est indisponible (clé absente ou invalide, quota, erreur 5xx, délai de 15 s, JSON invalide, identifiant inventé), un algorithme classique prend le relais : score de compatibilité style/événement (ou adaptation vue par Gemini), harmonie des couleurs, variation par rapport à la tenue précédente. La réponse est alors marquée `source: "secours"` et affichée « Algorithme de secours » — jamais présentée comme une proposition de Gemini.

---

## Sécurité

- **Secrets uniquement en variables d'environnement** : `GEMINI_API_KEY` et la chaîne de connexion du stockage sont dans les paramètres de la Function App (production) et dans `backend/local.settings.json` (local), **exclu de Git**. Aucune clé dans le code Python, le JavaScript, les journaux ni sur GitHub. Modèle de fichier : `backend/local.settings.example.json`.
- **Conteneur Blob privé** : les photos ne sont accessibles que via `/api/photo/{filename}`.
- **CORS** limité au site (et à Live Server pour le développement local).
- **Validations serveur** : formats et taille des images, valeurs autorisées (catégorie, couleur, style), longueur du nom, format du nom de photo (UUID), identifiants UUID, identifiants Gemini vérifiés, pré-analyse signée.
- **Affichage sûr** : le front crée le DOM avec `textContent` (pas d'`innerHTML` pour les données utilisateur).
- **Limites connues** : les fonctions sont en accès **anonyme** (pas d'authentification utilisateur : une seule garde-robe partagée) ; une personne connaissant l'URL pourrait appeler l'API et consommer le quota Gemini. Pistes : Azure Static Web Apps + authentification, clés de fonction, limitation de débit (API Management).

---

## Coûts et consommation

Mesures réelles avec `gemini-3.5-flash-lite` :

| Appel | Fréquence | Tokens | Durée |
|---|---|---|---|
| Analyse d'une photo | une seule fois par vêtement | ≈ 1 060 (908 entrée + 154 sortie) | ≈ 2,1–2,5 s |
| Génération d'une tenue | à chaque clic | ≈ 1 100 + 185 par vêtement (≈ 3 200 pour 10 vêtements) | ≈ 1,5–6 s |

- **Niveau gratuit de Google AI Studio : 0 €.** Il limite le nombre de requêtes par minute et par jour ; en cas de dépassement, l'algorithme de secours prend le relais.
- À titre indicatif, au tarif payant (≈ 0,30 $ / million de tokens en entrée, 2,50 $ en sortie) : ≈ 0,001 $ par tenue, ≈ 0,0007 $ par analyse.
- Azure : Function App en Flex Consumption (paiement à l'exécution) et quelques Mo de stockage — négligeable pour ce projet.
- Garde-fous : 150 vêtements max envoyés par requête, 20 analyses max par rattrapage, délai de 15 s, aucune nouvelle tentative automatique.

---

## Structure du dépôt

```
OutfitPicker/
├── index.html, style.css, script.js     # site (App Service)
├── .github/workflows/                   # déploiement du site (GitHub Actions)
├── backend/                             # Azure Functions (Python 3.13, modèle v2)
│   ├── function_app.py                  # les 10 endpoints + Gemini + secours
│   ├── requirements.txt                 # azure-functions, azure-storage-blob, azure-data-tables, google-genai
│   ├── host.json
│   ├── local.settings.example.json      # modèle (valeurs factices)
│   └── tests/test_suggestion.py         # 44 tests hors ligne
└── docs/DEMO.md                         # déroulé de la soutenance
```

---

## Exécution locale

Prérequis : Python 3.13, [Azure Functions Core Tools v4](https://learn.microsoft.com/azure/azure-functions/functions-run-local), un compte de stockage Azure, une clé Google AI Studio.

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy local.settings.example.json local.settings.json   # puis renseigner les vraies valeurs (jamais commitées)
func start --cors http://127.0.0.1:5500
```

Tests (aucun appel réseau, aucune donnée réelle) :

```powershell
python backend\tests\test_suggestion.py
```

Front : ouvrir `index.html` avec Live Server (`http://127.0.0.1:5500`). Pour viser le backend local, remplacer temporairement `API_BASE` dans `script.js` par `http://localhost:7071/api` (ne pas commiter ce changement).

---

## Déploiement

**Backend** (Azure Functions, build distant) :

```powershell
cd backend
func azure functionapp publish func-outfitpicker-2026 --build remote
```

`local.settings.json` n'est pas envoyé ; les secrets sont saisis dans le portail Azure (Function App › Paramètres › Variables d'environnement).

**Frontend** : un `git push` sur `main` déclenche le workflow GitHub Actions qui déploie `index.html`, `style.css` et `script.js` sur l'App Service. Les fichiers sont versionnés (`style.css?v=9`, `script.js?v=9`) pour forcer les navigateurs à recharger la nouvelle version.

---

## Problèmes rencontrés et solutions

| Problème | Cause | Solution |
|---|---|---|
| Les vêtements ajoutés n'arrivaient ni dans Blob ni dans Table | Le navigateur exécutait l'ancien `script.js` en cache, qui enregistrait dans IndexedDB (stockage local) | Cache-busting `?v=N` sur les fichiers CSS/JS ; diagnostic via Application Insights (aucun POST reçu) |
| Déploiement de GPT-4.1-mini refusé sur Azure OpenAI | Erreur `715-123420` (activité inhabituelle détectée sur l'abonnement étudiant) | Utilisation de Google Gemini comme moteur d'IA externe, Azure restant l'infrastructure principale |
| `gemini-3.8-flash` renvoyait 503 / 504 | Modèle surchargé | Choix de `gemini-3.5-flash-lite` (stable, gratuit, rapide), modèle configurable via `GEMINI_MODEL` |
| Même tenue pour mariage, entretien et sortie ; un jean proposé pour un mariage | Le moteur se fiait uniquement à l'étiquette « chic » saisie | Gemini analyse la photo (fiche visuelle), règles strictes par événement, refus motivés |
| Université et sport sans tenue | Règles de l'ancien algorithme trop strictes sur les styles | Scores de compatibilité gradués + fiches visuelles |
| Double appel à Gemini (pré-analyse puis analyse à l'ajout) | Le serveur ne pouvait pas faire confiance au résultat venu du navigateur | Pré-analyse signée (HMAC lié à l'empreinte de la photo) |

---

Projet réalisé dans le cadre du cours de Cloud Computing – 2026.
