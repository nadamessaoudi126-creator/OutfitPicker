# Soutenance OutfitPicker – déroulé de la démo (≈ 10 min)

## Avant la soutenance (la veille et 30 min avant)

- [ ] Ouvrir le site et faire **Ctrl+F5** (dernière version : `script.js?v=9`).
- [ ] Vérifier que l'API répond : `/api/hello` → 200.
- [ ] Générer une tenue « Université » : le badge doit être **« ✦ Généré par Gemini »**.
- [ ] Préparer **2 photos** de vêtements sur le bureau (dont une pièce habillée : chemise, pantalon de costume, escarpins ou derbies).
- [ ] Onglets ouverts : site, portail Azure (groupe `rg-outfitpicker`), GitHub (dépôt + Actions), Application Insights.
- [ ] Prendre les captures d'écran de la liste plus bas (plan B si le réseau est mauvais).

---

## Déroulé minute par minute

### 0:00 – Introduction (1 min)
**Montrer :** la page d'accueil.
**Dire :** « OutfitPicker est une garde-robe intelligente dans le cloud. On photographie ses vêtements, et une IA, Google Gemini, compose une tenue adaptée à un événement : université, soirée, formel (entretien, réunion), sport ou sortie. L'infrastructure est entièrement sur Azure. »

### 1:00 – Architecture (2 min)
**Montrer :** le schéma du README, puis le groupe de ressources dans le portail Azure.
**Dire :**
- « Le site est un front HTML/CSS/JS hébergé sur **Azure App Service**, déployé automatiquement par **GitHub Actions** à chaque push. »
- « Le backend est une **Azure Function App** en Python 3.13, en **Flex Consumption** : on ne paie qu'à l'exécution. »
- « Les photos sont dans **Blob Storage**, dans un conteneur **privé** ; les fiches des vêtements sont dans **Table Storage**. »
- « Gemini est appelé uniquement depuis le backend : la clé est une **variable d'environnement**, elle n'est jamais envoyée au navigateur ni sur GitHub. »
- « **Application Insights** trace les requêtes et les erreurs. »

### 3:00 – Ajouter un vêtement (2 min)
**Faire :** « Ma garde-robe » › choisir une photo.
**Montrer :** « Gemini analyse la photo… », puis le nom, la catégorie, la couleur et le style pré-remplis (« ✦ suggéré par Gemini »).
**Dire :** « Gemini **voit** la photo. Il propose les champs, l'utilisateur peut les corriger. Le style peut même être laissé à Gemini. »
**Faire :** cliquer sur « Ajouter le vêtement ».
**Dire (phrase-clé) :** « La photo n'est analysée **qu'une seule fois**, environ 1 000 tokens. Le résultat est signé par le serveur et réutilisé à l'enregistrement : pas de second appel à l'IA. »
**Montrer :** la nouvelle carte (« ✦ type reconnu »), puis le Blob et la ligne dans la Table dans le portail (colonnes `ia_*`).

### 5:00 – Garde-robe (1 min)
**Montrer :** les filtres catégorie / couleur / style, le compteur, une carte.
**Dire :** « Chaque carte affiche ce que Gemini a reconnu sur la photo. »

### 6:00 – Générer des tenues (3 min)
1. **Université** → tenue + badge « ✦ Généré par Gemini » + explication. Cliquer sur une pièce du collage → panneau « Vu par Gemini » (description, élégance ●●○○○).
2. **Générer une autre tenue** → une combinaison différente si la garde-robe le permet.
3. **Formel** → refus motivé, par exemple : « Un jean ne convient pas à un rendez-vous formel. Il faudrait ajouter : un pantalon de costume ou une jupe droite… »
**Dire (phrases-clés) :**
- « L'ancien moteur se fiait à l'étiquette "chic" : il proposait un jean pour un mariage (aujourd'hui : un rendez-vous formel). Maintenant, Gemini juge le vêtement **réel** vu sur la photo. »
- « Gemini ne peut pas inventer de vêtement : chaque identifiant qu'il renvoie est **vérifié côté serveur** (il doit exister et être dans la bonne catégorie). »
- « Si Gemini est indisponible (quota, panne, délai), un **algorithme de secours** prend le relais, et c'est affiché honnêtement. »

### 9:00 – Conclusion (1 min)
**Dire :** « Azure reste l'infrastructure : hébergement, serverless, stockage, supervision. Gemini n'est qu'un service d'IA externe appelé par le backend. Coût : 0 € avec le niveau gratuit, environ un dixième de centime par tenue au tarif payant. »
**Pistes d'amélioration :** authentification des utilisateurs (une garde-robe par personne), limitation de débit, météo, historique des tenues.

---

## Plan B si Gemini est indisponible

- La génération fonctionne quand même : badge **« Algorithme de secours »** avec la raison (« Quota Gemini dépassé », etc.).
- **Dire :** « C'est voulu : l'application reste disponible même si le service d'IA externe tombe. Le secours utilise les fiches visuelles déjà enregistrées. »
- L'ajout de vêtement fonctionne aussi : le formulaire se remplit à la main et le style reste « À déterminer ».
- Si tout le réseau tombe : montrer les captures d'écran ci-dessous.

---

## Captures d'écran à prendre pour le rapport

**Portail Azure**
1. Groupe de ressources `rg-outfitpicker` (liste des ressources).
2. App Service `outfitpicker-2026` (vue d'ensemble, URL).
3. Function App `func-outfitpicker-2026` : vue d'ensemble + liste des **10 fonctions**.
4. Function App › Variables d'environnement : **noms seulement** (masquer les valeurs !).
5. Function App › CORS.
6. Compte de stockage › conteneur `vetements` (niveau d'accès **privé**, liste des photos).
7. Compte de stockage › table `vetements` (une ligne avec les colonnes `ia_*`).
8. Application Insights : requêtes / temps de réponse.

**GitHub**
9. Dépôt (README affiché).
10. Onglet Actions : un déploiement réussi.

**Site**
11. Page d'accueil.
12. Formulaire pré-rempli par Gemini (« ✦ suggéré par Gemini »).
13. Garde-robe filtrée (par exemple catégorie « Bas »).
14. Tenue générée : collage + badge Gemini + explication + panneau « Vu par Gemini ».
15. Refus motivé (Formel ou Sport) avec « Il faudrait ajouter ».
16. Version mobile (outils de développement › 390 px).

⚠ Ne jamais montrer la valeur de `GEMINI_API_KEY` ni la chaîne de connexion du stockage.

---

## Questions probables du jury

**Pourquoi Gemini et pas Azure OpenAI ?**
Le déploiement de GPT-4.1-mini a été bloqué par Azure (erreur `715-123420`, activité inhabituelle sur l'abonnement étudiant). Gemini est utilisé comme service externe ; tout le reste (hébergement, calcul, stockage, supervision) est sur Azure. Le code isole l'appel à l'IA dans une fonction, donc changer de fournisseur serait simple.

**Où est stockée la clé API ? Peut-elle fuiter ?**
Dans les variables d'environnement de la Function App (et dans `local.settings.json` en local, exclu de Git). Le navigateur ne la voit jamais : il appelle notre API, qui appelle Gemini.

**Comment êtes-vous sûrs que l'IA n'invente pas de vêtement ?**
La réponse est un JSON imposé par un schéma. Chaque identifiant est vérifié côté serveur : il doit exister dans la table et être dans la bonne catégorie. Sinon, la réponse est rejetée et le secours prend le relais.

**Combien ça coûte ?**
0 € avec le niveau gratuit. Mesuré : environ 1 060 tokens par analyse de photo (une seule fois par vêtement), environ 1 100 + 185 tokens par vêtement pour une tenue. Au tarif payant, environ 0,001 $ par tenue. Côté Azure : Flex Consumption (paiement à l'usage) et quelques Mo de stockage.

**Pourquoi Azure Functions plutôt qu'un serveur classique ?**
Serverless : pas de serveur à gérer, mise à l'échelle automatique, facturation à l'exécution, idéal pour une API à faible trafic.

**Pourquoi Blob + Table et pas une base SQL ?**
Les photos sont des fichiers binaires (Blob est fait pour ça) ; les fiches sont des documents simples sans jointures. Table Storage est très bon marché et suffit. Une base comme Cosmos DB serait une évolution possible.

**Pourquoi les photos ne sont-elles pas publiques ?**
Le conteneur est privé : les photos passent par `/api/photo/{nom}`, ce qui permet de contrôler l'accès et de valider les noms de fichiers.

**Que se passe-t-il si Gemini est en panne ?**
Algorithme de secours (règles de style, adaptation vue sur les photos, harmonie des couleurs), affiché comme tel. L'ajout de vêtements reste possible.

**Limites actuelles ?**
API anonyme (pas de comptes utilisateurs : une seule garde-robe), donc pas de limitation de débit par utilisateur. Évolutions : authentification (Entra ID / Static Web Apps), clés de fonction, API Management.

**Comment avez-vous testé ?**
44 tests automatiques hors ligne (validation des réponses de l'IA, erreurs 401/403/429/5xx/timeout, secours, validations, signature), tests en local avec `func start`, puis vérifications en production (endpoints, CORS, navigateur).
