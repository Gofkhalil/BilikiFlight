# Vérification de la livraison

## Environnement de validation

Python 3.12, FastAPI, SQLAlchemy, SQLite, PostgreSQL 16.2, Node.js 24, TypeScript, Vite et Chromium piloté par Playwright. Les contrôles locaux emploient des bases temporaires. Les dates de recherche de la suite navigateur sont calculées à partir du jour du test.

| Vérification exécutée | Résultat |
|---|---|
| Suite backend d’origine avant modification | 11 tests réussis |
| Suite backend de la livraison | 27 tests réussis |
| Compilation TypeScript et bundle de production | Réussie |
| Parcours Chromium sur frontend et backend réels avec frontières fournisseur simulées | 9 scénarios réussis |
| Migration d’une base construite par les modèles de l’archive v2 | Utilisateur, référence Stripe, conversation et message conservés, dossier v3 créé à la reprise |
| PostgreSQL 16.2 en UTF-8 | Migrations appliquées, 18 tables avec la table de version, écriture et relecture d’un dossier |
| Interface responsive | Accueil 1440 × 900, parcours mobile 390 × 844, navigation du carnet et absence de débordement horizontal sur l’accueil |

## Parcours navigateur

1. Création du compte, édition du profil, rechargement, déconnexion et connexion avec relecture du nom.
2. Lecture et acceptation du mandat, confirmation de révocation et consultation de l’historique.
3. Ajout d’une carte par le parcours SetupIntent, confirmation simulée, affichage du dernier groupe de chiffres et suppression.
4. Panne simulée de LM Studio, message d’erreur, nouvel essai et reprise du même dossier sans dupliquer le message.
5. Vol et hôtel depuis la conversation, comparaison de deux hôtels, choix de la combinaison, autorisations distinctes, confirmations puis lecture des trois PDF.
6. Navigation mobile, ouverture de la démonstration, sélection d’une combinaison, contrôle du total et persistance d’un favori.
7. Sélection, paiement simulé et confirmation du vol seul.
8. Recherche hôtelière depuis la page Hôtels, comparaison, chambre, devis, paiement simulé et confirmation hôtelière.
9. Enregistrement d’une carte de test, puis autorisation et confirmation d’un vol et d’un hôtel avec cette carte. Le simulateur exige une URL de retour et refuse le paramètre Stripe `payment_method_types` lors de la création des intentions.

Les doubles se trouvent dans `backend/tests/ui_server.py`, `backend/tests/nuitee_fixture.py` et `frontend/e2e/stripe-double.js`. Les tests navigateur exercent les vrais formulaires, cookies, jetons CSRF, écritures SQL, écrans de paiement et téléchargements. Les réponses de LM Studio, Duffel, Nuitée, Stripe et du formulaire Stripe hébergé sont remplacées dans cette suite. Le challenge 3D Secure d’une banque et les délais réseau des fournisseurs exigent leurs environnements de test.

## Points vérifiés côté serveur

Les tests couvrent l’authentification, l’autorisation du mandat, l’isolation du dossier d’un autre utilisateur, le contrôle de l’origine, les changements concurrents de sélection, la confidentialité de l’export, les jetons de récupération à usage unique, l’invalidation de session, les montants en unités mineures, le refus des clés de modes différents, les signatures et doublons de webhooks, les pièces PDF et le ZIP. Deux transactions concurrentes sur le même achat ne créent qu’un seul dossier. Un résultat fournisseur incertain empêche une seconde création lors de la synchronisation suivante.

Le moteur est testé avec des réponses HTTP contrôlées, dont un serveur qui refuse le premier schéma et accepte le second appel, une action hors périmètre et un modèle visible qui n’est pas chargé. Les calculs refusent d’additionner EUR et USD. Le classement vérifie les équipements publiés avant de les citer.

## Accès externes restant à valider

| Dépendance | Vérification à effectuer sur votre installation |
|---|---|
| Votre LM Studio et les poids de Qwen | Charger le modèle, contrôler les deux endpoints et évaluer de vraies demandes en français et en anglais sur votre GPU |
| Duffel Flights et solde de test | Recherche avec le token du compte, revérification, création d’une commande de test et comparaison des références |
| Clé Nuitée Connect | Contrôle d’accès, recherche, chambres, devis et réservation d’un tarif payable immédiatement pour le compte marchand |
| Stripe du marchand | Création de carte dans Elements, scénario SCA, refus, autorisation, capture, reçu et notification signée via Stripe CLI |
| SMTP | Réception du lien de récupération dans une boîte réelle |
| Rapprochement externe | Livraison des webhooks depuis les tableaux de bord et vérification des opérations de remboursement dans le compte de test |
| Windows | Les commandes sont fournies pour PowerShell. Les exécutions automatisées de cette livraison ont eu lieu sous Linux. |

## Périmètre fonctionnel

La recherche accepte les classes et trajets pris en charge par Duffel, les adultes et les âges des enfants. Pour l’hôtel, le formulaire de confirmation identifie les voyageurs adultes du séjour. Le chat peut transmettre les âges des enfants à Nuitée pour la recherche. Les tarifs à payer sur place et les cas exigeant des documents d’identité particuliers peuvent nécessiter une finalisation assistée. Les numéros de passeport en clair sont refusés. Les dates flexibles peuvent être explorées en changeant la date de la recherche. L’application ne calcule pas une matrice complète de tarifs par date.

Les montants du carnet restent des estimations jusqu’aux devis de chaque prestation. Les devises différentes sont affichées séparément. Les équipements proviennent des fiches fournisseur. Une préférence subjective peut demeurer sans correspondance documentée. Les adresses géographiques disponibles ouvrent la carte interactive OpenStreetMap. Les billets et les reçus dépendent des pièces réellement émises.

Les mandats par carte enregistrent leur périmètre, leur plafond, leur échéance, leur déclencheur et leur révocation. Le flux d’achat livré exige une validation individuelle du voyageur. Les confirmations et formulaires emploient le français. Le moteur local peut converser en français ou en anglais.

Le consentement est un enregistrement applicatif horodaté et versionné. La qualification juridique d’une signature, les conditions commerciales, l’assurance de responsabilité, la conservation des données, l’exploitation distribuée, la supervision et l’homologation financière restent à traiter avant ouverture commerciale. La limitation de débit intégrée est locale à un processus. Un déploiement multi-instance exige de mutualiser cette limite. Les opérations exceptionnelles sans correspondance vérifiable nécessitent un opérateur.
