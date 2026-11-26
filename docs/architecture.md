# Architecture de BilikiFlight

## Audit de la v2

L’archive source contient FastAPI, SQLAlchemy, React, TypeScript, Vite, un adaptateur HTTP Stripe, Duffel Flights et Stays, un agent LM Studio et la génération PDF. Les 11 tests de la v2 ont réussi avant les modifications avec des fournisseurs simulés. L’archive source ne contenait ni base utilisateur ni fichier de secrets.

| Observation dans le code d’origine | Conséquence possible | Changement v3 |
|---|---|---|
| Une seule origine CSRF acceptée, port Vite susceptible de changer | Une session valide pouvait recevoir un 403 sur une mutation depuis une autre origine | Origines locales explicites, port strict, proxy même origine et tests d’acceptation et de refus |
| Le code envoyait `allowed_payment_method_types` pour les intentions Stripe | Le serveur Stripe attend `payment_method_types` | Encodage corrigé pour carte et paiement |
| La carte utilisée était la première de la liste | La carte affichée ou souhaitée pouvait différer | Choix de carte et vérification de son appartenance côté serveur |
| Vérification d’un achat existant puis insertion en deux temps | Deux requêtes concurrentes pouvaient créer deux dossiers | Clé primaire de réservation et intention Stripe idempotente |
| Gestion globale des exceptions du LLM | Un échec de schéma et un port inaccessible donnaient le même diagnostic | Sortie structurée validée, second essai sans contrainte de génération si refus du format, diagnostic distinct |
| Historique des messages, sans état métier persistant du séjour | Perte du budget, du contexte ou de la sélection lors d’une modification | Critères, inventaire et sélection versionnés en base |
| La v2 connaissait déjà les chambres, devis et PDF | Les hôtels existaient, mais leurs offres restaient isolées des vols | Combinaisons, comparateur, sélection depuis la conversation et dossier commun |
| L’alias Lucide dans cette archive est déjà `Plane as Airplane` | L’ancien incident d’import ne se reproduit pas avec cette archive | Import valide conservé, compilation et ouverture dans Chromium vérifiées |
| La clé de session par défaut déclenchait seulement un avertissement | Une instance mal configurée pouvait démarrer | Initialisation privée du secret et refus de démarrer avec un exemple connu |
| `create_all` au démarrage, sans version de schéma | Impossible de suivre l’évolution d’une base installée | Baseline Alembic v2 et migrations additives |

L’origine exacte d’un ancien 403 sur le PC du propriétaire exige sa requête réseau et la réponse associée. Le serveur distingue le jeton CSRF absent, l’origine refusée, le contrat insuffisant et le périmètre de carte dépassé.

## Parcours des données

```mermaid
flowchart TD
  Browser["Navigateur React"] --> API["FastAPI et session"]
  Browser --> Elements["Stripe Elements"]
  API --> State["Dossier SQL versionné"]
  API --> Model["LM Studio local"]
  Model --> Decision["Décision JSON validée"]
  Decision --> Search["Recherches Duffel"]
  Search --> State
  API --> Checkout["Validation du prix et du consentement"]
  Checkout --> Authorization["Autorisation Stripe"]
  Authorization --> Supplier["Commande Duffel"]
  Supplier --> Capture["Capture et documents"]
```

| Module | Responsabilité |
|---|---|
| `app/local_model.py` | Contrôle du modèle, décisions typées en français ou en anglais |
| `app/planning.py` | Outils de recherche, classement, combinaisons et budget |
| `app/workspace.py` | Dossiers privés, démonstration, préférences, mandats, exports et PDF |
| `app/duffel.py`, `app/stays.py` | Places, vols, chambres, devis et confirmations |
| `app/payments.py`, `app/financial.py`, `app/operations.py` | Consentement, idempotence, rapprochement, reprise et événements signés |
| `frontend/src/Planner.tsx`, `Compare.tsx` | Conversation, choix, comparateur et carnet latéral |
| `frontend/src/ReservationViews.tsx`, `HotelExperience.tsx` | Voyageurs, mandat, Stripe Elements et réservation de chaque prestation |
| `frontend/src/App.tsx` | Routes, session et invalidation du cache TanStack Query |

## Schéma et propriété

`users` possède ses voyageurs, conversations, recherches, devis, réservations et consentements. Une conversation possède ses messages et son dossier. `trip_plans.revision` détecte les modifications concurrentes. Les offres utilisées par un achat sont contrôlées en base pour le compte connecté. Les offres fictives de la démonstration vivent uniquement dans le dossier de démonstration.

Les tables de la v2 conservent leurs noms et leurs identifiants. La v3 ajoute les dossiers, les protections d’achat concurrent, les jetons de récupération à usage unique et la version des sessions. Le contrat signé conserve son horodatage et sa version. Un enregistrement d’audit relie l’autorisation de chaque achat au montant, à la devise, à la prestation et au consentement. Les identifiants de carte Stripe sont des références tokenisées. L’application ne reçoit ni PAN ni CVC.

## États et reprise

| État | Signification et action |
|---|---|
| `collecting`, `offers`, `selected` | Le dossier évolue avec les critères et les choix du voyageur |
| `awaiting_payment`, `requires_action` | Reprendre la même intention dans Compte → Cartes si le formulaire a été fermé |
| `fulfilling` | Une seule routine a acquis le droit de créer la réservation |
| `booked` | Confirmation du fournisseur et capture Stripe obtenues |
| `payment_failed` | Redemander le statut et reprendre la même intention lorsque Stripe autorise un nouvel essai |
| `manual_review` | Résultat incertain, réponse 202, consentement révoqué ou transaction à rapprocher |
| `capture_failed` | Le fournisseur a confirmé la prestation. Le rapprochement porte uniquement sur son règlement |
| `cancelled`, `refund_pending`, `refunded` | Suivi de la libération de l’autorisation ou de la restitution d’un débit |

Le voyageur autorise indépendamment le prix final du vol et celui de la chambre. Une combinaison peut donc comporter une prestation confirmée et une autre en attente. La capture s’effectue après la confirmation de la prestation correspondante. Les refus définitifs identifiés déclenchent une tentative de libération de l’autorisation. Un résultat ambigu conserve le dossier pour rapprochement. Un événement positif tardif peut rattacher une confirmation dont les références et les montants correspondent. L’écran administrateur permet une reprise à partir d’un identifiant fournisseur vérifié.

Un arrêt brutal durant `fulfilling` peut laisser un dossier en attente d’examen. L’opérateur consulte d’abord les deux tableaux de bord. Il peut rattacher une commande confirmée et reprendre la capture, ou traiter une restitution après vérification de l’échec fournisseur. Le cas où Stripe a reçu une intention juste avant une panne de persistance nécessite d’identifier cette intention par sa métadonnée de réservation dans le tableau de bord Stripe. Chaque décision financière doit porter sur le dossier existant.
