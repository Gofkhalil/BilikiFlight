# BilikiFlight

BilikiFlight recherche les vols auprès de Duffel et les hôtels auprès de Nuitée Connect (LiteAPI). Le parcours hôtel fonctionne depuis la page Hôtels ou le planificateur de voyage.

## Installation complète dans un dossier neuf

Sous Windows, extrayez cette archive dans un dossier neuf, puis ouvrez PowerShell dans le sous-dossier `BilikiFlight` qui contient `backend` et `frontend`.

```powershell
.\installer_bilikiflight.cmd
notepad .\backend\.env
.\start.cmd
```

Enregistrez votre configuration avant de démarrer les services. Le script d’installation crée ou retrouve le venv dans `backend/.venv`, installe les dépendances Python, prépare le fichier `backend/.env`, applique les migrations Alembic, installe les paquets npm avec le fichier verrou et compile le frontend. Si nécessaire, le script Windows essaie d’installer Python 3.12 et Node.js LTS avec WinGet. Une demande d’autorisation Windows peut apparaître.

Sous Git Bash, Linux ou macOS, avec Python et Node.js déjà installés, exécutez `bash installer_bilikiflight.sh` depuis le dossier du projet. Le script affiche les commandes de démarrage à la fin. Pour les lancements suivants, les dépendances du projet sont déjà installées.

Le premier démarrage dans un nouveau dossier utilise une nouvelle base SQLite. Si vous avez déjà un fichier `backend/.env` dans ce même dossier, l’installation reprend cette configuration, notamment son URL de base de données. Le programme crée un secret JWT quand sa valeur est vide ou celle de l’exemple. Une nouvelle installation nécessite de renseigner les clés des services souhaités. La recherche hôtelière utilise `NUITEE_API_KEY`. Les sections ci-dessous couvrent Duffel, Stripe et le modèle local dans LM Studio.

## Installer la mise à jour hôtel sur la v3

1. Arrêtez le backend et le frontend avec Ctrl+C. Extrayez le ZIP dans le dossier parent de votre projet. Pour une installation dans `D:\projects\BilikiFlight`, la destination d’extraction est `D:\projects`. L’archive fournit les sources, le lanceur et les exemples de configuration. Votre fichier personnel `backend/.env` et votre base locale sont conservés.
2. Ouvrez `backend/.env`. Sur une installation neuve, copiez d’abord `backend/.env.example` vers `backend/.env`. Renseignez votre clé de test dans cet exemple.

```dotenv
NUITEE_API_KEY=VOTRE_CLE_SANDBOX
NUITEE_MODE=sandbox
NUITEE_GUEST_NATIONALITY=MA
```

3. Depuis le dossier du projet, exécutez `.\start.cmd`. Le lanceur installe les dépendances et ouvre deux terminaux. Connectez-vous sur http://localhost:5173 et autorisez la recherche dans **Mon espace → Contrat**. Dans **Hôtels**, recherchez **Paris, FR** avec des dates futures. **Voir les chambres** affiche les offres pour votre groupe. **Obtenir le devis** revérifie le prix auprès de Nuitée.
4. Pour tester aussi la réservation, renseignez vos deux clés Stripe de test existantes et réglez `ENABLE_STAY_BOOKINGS=true` et `ENABLE_PAYMENT_CAPTURE=true`. Redémarrez le backend après la modification. Ajoutez les voyageurs adultes et autorisez les réservations dans le contrat. Après confirmation, retrouvez le séjour et son PDF dans **Mes voyages**.
5. En mode sandbox, le moyen de règlement marchand `ACC_CREDIT_CARD` simule le règlement fournisseur. Le mode réel nécessite une clé Nuitée de production, une carte de règlement marchand enregistrée chez Nuitée, `NUITEE_MODE=live` et les clés Stripe de production correspondantes.

La recherche et le devis requièrent seulement la clé Nuitée. Le compte utilisateur et son mandat restent nécessaires. Une recherche de destination utilise un code IATA en majuscules, un couple explicite comme `Paris, FR` ou le nom d’une ville résolue localement avec GeoNames. Pour les homonymes, le pays de la ville la plus peuplée est proposé par défaut. Précisez le pays pour choisir une autre destination. La nationalité du profil au format ISO à deux lettres prévaut sur le réglage `NUITEE_GUEST_NATIONALITY`. La page Hôtels utilise l’euro, tandis que l’assistant transmet la devise du voyage. Les offres d’une ancienne recherche Duffel doivent être renouvelées. Les réservations Duffel existantes conservent leur fournisseur et leurs références.

## Premier démarrage sous Windows

Installez Python 3.11 ou 3.12 et Node.js 22.12 ou plus récent, avec npm. Décompressez l’archive. Depuis le dossier qui contient les scripts, lancez dans PowerShell :

```powershell
.\start.cmd
```

Le script ouvre deux fenêtres. La première installe le backend dans `backend/.venv`, initialise `backend/.env`, applique les migrations et lance FastAPI. La seconde installe les versions npm du fichier verrou et lance Vite. Gardez les deux fenêtres ouvertes pendant la démonstration.

Ouvrez **http://localhost:5173** après le démarrage des deux services. L’API se trouve sur **http://127.0.0.1:8000/docs**. Le premier lancement télécharge les dépendances. Pour utiliser vos terminaux existants, lancez `.\start_backend.ps1` et `.\start_frontend.ps1` séparément. Sous macOS ou Linux, exécutez `bash start.sh` depuis le même dossier.

### Reprendre une installation v2

1. Arrêtez l’ancien serveur et faites une sauvegarde de sa base et de son fichier `backend/.env`. Avec SQLite en mode WAL, fermez les connexions avant la copie ou utilisez l’outil de sauvegarde SQLite.
2. Décompressez la v3 dans un dossier distinct. Copiez la base SQLite et le fichier de configuration dans son sous-dossier `backend`. Pour PostgreSQL, conservez l’URL de connexion à la base sauvegardée.
3. Conservez le secret JWT personnel, les identifiants fournisseur et la même base. Complétez les nouvelles variables en vous servant de `.env.example` comme référence. Les scripts préservent les secrets déjà configurés.
4. Lancez la v3. La migration `001_v2` adopte le schéma v2 et `002_planner` ajoute les tables du planificateur. Cette reprise vise le schéma de l’archive v2 fournie. Une variante locale modifiée exige de comparer ses tables à la baseline avant migration.

### Essayer l’interface sans clé

Depuis la page d’accueil, cliquez sur **Ouvrir un voyage de démonstration**, puis créez un compte. Comparez les hôtels d’Istanbul, choisissez la combinaison économique et ouvrez le carnet de voyage. Le montant fictif de **810 EUR pour deux** regroupe le vol et six nuits. Téléchargez le dossier PDF, marquez-le en favori, puis retrouvez-le dans votre compte. Les exemples portent la mention « Démonstration ». Les prestataires ne sont pas appelés dans ce parcours.

## Connecter le conseiller de voyage

Dans **LM Studio → Developer**, chargez `qwen/qwen3.5-9b`, choisissez le port **1235** et démarrez le serveur. Conservez ces valeurs dans `backend/.env` :

```dotenv
USE_OLLAMA=true
LLM_PROVIDER=bionic
BIONIC_URL=http://127.0.0.1:1235/v1
BIONIC_MODEL=qwen/qwen3.5-9b
LLM_TIMEOUT=100
```

`USE_OLLAMA` est l’interrupteur historique de la v2. Les requêtes de cette application vont à LM Studio. Si votre serveur exige un jeton, renseignez `BIONIC_API_KEY`. Le contrôle de démarrage appelle `/v1/models`. Le diagnostic utilise également `/api/v1/models` si disponible pour distinguer un modèle visible d’une instance chargée. Le moteur propose une décision JSON. Le backend valide cette décision et choisit les outils autorisés. Le modèle peut fonctionner sans tool calling natif.

```powershell
Invoke-RestMethod http://127.0.0.1:1235/v1/models
```

L’adresse de boucle locale désigne la machine du backend. Pour une installation ultérieure sur une autre machine, configurez une adresse privée accessible depuis le backend, l’authentification LM Studio et un transport protégé.

## Rechercher et acheter en environnement fournisseur de test

1. Renseignez un **token Duffel de test** dans `DUFFEL_TOKEN`. Gardez `DUFFEL_MODE=test`. Les recherches de vols utilisent les suggestions de lieux et les Offer Requests de Duffel.
2. Renseignez votre clé sandbox Nuitée pour les hôtels. Le diagnostic admin teste séparément les vols Duffel et les hôtels Nuitée. Une recherche avec zéro résultat signifie que l’accès a répondu pour ces critères.
3. Configurez les clés Stripe du même environnement dans `STRIPE_SECRET_KEY` et `STRIPE_PUBLISHABLE_KEY`. Dans le Dashboard Stripe de cet environnement, activez **Cartes** dans les paramètres des moyens de paiement. Pour un parcours exclusivement par carte, gardez uniquement **Cartes** dans la configuration par défaut du compte utilisé par BilikiFlight. La saisie de carte passe par Stripe Elements. Le backend vérifie la propriété de la carte avant son utilisation.
4. Ajoutez un voyageur dans **Mon profil → Voyageurs**. Dans **Contrat**, acceptez la recherche. Pour acheter, cochez également l’autorisation de réserver. Pour enregistrer une carte, autorisez spécifiquement cette action et définissez le plafond et la devise.
5. Configurez les événements Stripe. Pour une validation locale, dans un troisième terminal, après connexion de la CLI Stripe à votre compte de test :

```powershell
stripe listen --events payment_intent.amount_capturable_updated,payment_intent.payment_failed --forward-to localhost:8000/api/payments/webhook
```

Copiez le secret de signature affiché dans `STRIPE_WEBHOOK_SECRET`. Pour Duffel, l’endpoint est `/api/duffel/webhook`. Configurez un endpoint de test HTTPS accessible par Duffel et conservez son secret dans `DUFFEL_WEBHOOK_SECRET`. Souscrivez à `order.created`, `order.creation_failed` et `stays.booking.created`. En local, la synchronisation de l’écran de paiement relit également l’intention côté serveur. La réception externe des webhooks nécessite un endpoint accessible.

6. Pour essayer la création d’une **commande de test**, activez `ENABLE_DUFFEL_ORDERS=true` ou `ENABLE_STAY_BOOKINGS=true` selon la prestation, puis `ENABLE_PAYMENT_CAPTURE=true`. Redémarrez le backend après une modification du fichier de configuration. Le solde marchand Duffel concerne les vols.
7. Dans **Assistant IA**, essayez « Je veux partir de Casablanca à Istanbul du 8 au 15 février 2027, pour deux adultes, avec un budget total de 1 500 EUR et un hôtel avec piscine. » Adaptez les dates à votre présentation. Essayez ensuite « Change l’hôtel mais garde le vol ». Les dates et les voyageurs restent dans le dossier.
8. Choisissez une combinaison. Vérifiez d’abord le vol, puis la chambre et son devis. Chaque prestation a son propre récapitulatif, ses conditions, son autorisation, son prix et sa confirmation. Retrouvez les documents dans **Mes voyages** et **Documents**.

### Règlement et documents

Stripe autorise la carte du client. BilikiFlight règle la commande fournisseur par solde Duffel pour les vols ou par le moyen marchand Nuitée pour les hôtels, puis capture le montant autorisé après confirmation. Pour les hôtels, le flux intégré prend en charge les tarifs `pay_now`. Les frais connus à régler à l’hébergement figurent au devis avec leur devise. Les montants de devises différentes restent séparés. Le PDF généré est un récapitulatif ou une confirmation. Un numéro de billet électronique est affiché seulement s’il figure dans `order.documents`. Un reçu Stripe est accessible lorsqu’il a été émis.

### Base PostgreSQL

Créez une base UTF-8 et un compte dédié ayant les droits de créer le schéma. Par exemple, dans `psql` sous un compte de gestion :

```sql
CREATE USER biliki;
\password biliki
CREATE DATABASE bilikiflight OWNER biliki ENCODING 'UTF8';
```

Configurez `DATABASE_URL=postgresql+psycopg://biliki:MOT_DE_PASSE_ENCODE@localhost:5432/bilikiflight`. Encodez les caractères spéciaux de l’identifiant ou du mot de passe pour l’URL. Le backend applique Alembic au démarrage. Le paramètre par défaut `sqlite:///./bilikiflight.db` permet la démonstration locale. Changer l’URL crée ou ouvre une autre base. La copie de données SQLite vers PostgreSQL constitue une opération de transfert distincte.

### Administration et réinitialisation de compte

Connectez-vous avec votre compte. Ouvrez **http://localhost:5173/api/auth/me** depuis le même navigateur et copiez votre `id` dans `ADMIN_USER_IDS` du backend. Redémarrez le serveur puis rechargez l’application. **Diagnostic** permet de contrôler le modèle, les intégrations, les événements et les dossiers à rapprocher. Les attributs de profil modifiables par l’utilisateur ne confèrent aucun droit administrateur.

Pour l’envoi des liens à usage unique, renseignez `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM` et, si nécessaires, `SMTP_USER` et `SMTP_PASSWORD`. Le serveur utilise STARTTLS. Les liens expirent après vingt minutes. Une réinitialisation invalide les sessions précédentes.

### Si une action affiche 403

Consultez le message de la réponse dans l’onglet Réseau. Pour une origine refusée, vérifiez l’URL exacte ouverte et les valeurs de `FRONTEND_ORIGIN` et `EXTRA_FRONTEND_ORIGINS`. Gardez le même hôte pendant une session. Pour un jeton CSRF manquant, reconnectez-vous via le frontend et vérifiez que les cookies sont présents. Pour un mandat ou plafond insuffisant, vérifiez la prestation, la carte et la devise dans Contrat. En HTTPS, activez `COOKIE_SECURE=true`.

## Vérifications et structure du projet

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
cd ..\frontend
npm.cmd run build
npx.cmd playwright install chromium
$env:BILIKI_TEST_PYTHON = (Resolve-Path ..\backend\.venv\Scripts\python.exe).Path
npm.cmd run test:e2e
```

Playwright démarre ses propres serveurs locaux sur les ports 8103 et 5183 et utilise une base temporaire. Son serveur et son double Stripe sont confinés aux sources de test. Pour utiliser un Chromium déjà installé, définissez `PLAYWRIGHT_CHROMIUM_EXECUTABLE` avec le chemin de son exécutable.

- [Audit et architecture](docs/architecture.md)
- [Résultats, limites et prérequis](docs/exigences_et_tests.md)
- [Documentation des intégrations et des images](docs/sources.md)
