# Héberger BilikiFlight

Extrais le ZIP dans le dossier de BilikiFlight qui contient `start.cmd`, `frontend` et `backend`. Ces fichiers s’ajoutent à la version que tu utilises déjà. Pour une présentation avec ton modèle LM Studio et tes comptes existants, suis la première méthode. Pour une application accessible quand ton PC est éteint, suis la deuxième.

## Démonstration depuis Windows

1. Dans LM Studio, charge ton modèle `qwen/qwen3.5-9b`. Dans **Developer**, démarre son serveur sur le port **1235**. Laisse **Serve on Local Network** désactivé. Vérifie que BilikiFlight utilise les clés de test pour la démonstration.
2. Crée un compte ngrok et copie l’authtoken de ton tableau de bord. Installe et configure ngrok avec PowerShell. Si Windows vient de l’installer, rouvre PowerShell pour qu’il retrouve la commande.

   ```powershell
   winget install ngrok -s msstore
   ngrok config add-authtoken "TON_AUTHTOKEN_NGROK"
   ```

3. Dans un premier terminal, lance le tunnel et garde-le ouvert.

   ```powershell
   ngrok http http://127.0.0.1:8080
   ```

4. Copie uniquement l’adresse `https://…` affichée à côté de **Forwarding**. Dans un autre PowerShell ouvert dans le dossier du projet, passe cette adresse au lanceur.

   ```powershell
   .\heberger-demo.cmd "https://TON-ADRESSE-NGROK"
   ```

5. Attends le message de démarrage d’Uvicorn. Ouvre l’adresse HTTPS depuis le téléphone en données mobiles, puis essaie de te connecter et d’envoyer un message à Biliki. Tu peux partager cette même adresse. Le script compile React, lance FastAPI sur le port 8080 et utilise l’environnement Python et les réglages de `backend/.env`. Garde ton PC éveillé, LM Studio et les deux terminaux ouverts. Pour arrêter le partage, appuie sur Ctrl+C dans le terminal ngrok.

Si tu reçois une erreur 403 à la connexion, compare l’origine visible dans le navigateur à l’adresse exacte donnée au lanceur. Si le chat indique que le modèle est indisponible, vérifie sur le PC le port 1235, le modèle chargé et, si tu l’utilises, le jeton de LM Studio. Le site local habituel peut toujours être démarré avec `start.cmd`.

[Installer ngrok sur Windows](https://ngrok.com/download/windows) · [Démarrer un serveur LM Studio](https://lmstudio.ai/docs/developer/core/server)

## Hébergement permanent sur Render

**Coût et données.** Cette configuration utilise un service Web payant avec un disque persistant pour conserver la base SQLite. Le nouveau site démarre avec une base vide. Les comptes que tu as créés sur ton PC restent dans sa base locale. Le service IA peut avoir sa propre facturation.

1. Place le projet corrigé et les fichiers de ce kit dans un dépôt GitHub privé. À la racine du dépôt, vérifie que tu vois `Dockerfile`, `frontend/` et `backend/`. Garde le fichier `.gitignore` du projet. Avant de publier, vérifie que les fichiers suivis excluent `backend/.env`, les bases SQLite, le venv et `node_modules`. Les clés API seront saisies directement dans Render.
2. Ouvre le tableau de bord Render, puis **New → Web Service**. Connecte ton dépôt et sélectionne le runtime **Docker**. Avec la disposition précédente, laisse **Root Directory** vide, utilise `./Dockerfile` et garde la commande de démarrage définie dans ce fichier. Choisis le nom du service, la région et une instance qui accepte un disque persistant.
3. Ajoute un disque persistant au chemin exact **/var/data**. Choisis la taille et vérifie le prix affiché avant de créer le service. Dans **Health Check Path**, indique `/api/health`.
4. Dans **Environment**, ajoute les paramètres du tableau. Génère ton secret JWT sur ton PC et conserve sa valeur dans Render d’un déploiement à l’autre.

   ```powershell
   .\backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

   | Variable Render | Valeur ou usage |
   | --- | --- |
   | `JWT_SECRET` | Valeur aléatoire générée ci-dessus |
   | `DATABASE_URL` | `sqlite:////var/data/bilikiflight.db` avec quatre barres après les deux-points |
   | `COOKIE_SECURE` | `true` pour le domaine HTTPS |
   | `DUFFEL_MODE` et `DUFFEL_TOKEN` | `test` et ton jeton de test Duffel pour les vols |
   | `NUITEE_MODE` et `NUITEE_API_KEY` | `sandbox` et ta clé sandbox Nuitée pour les hôtels |
   | `USE_OLLAMA` et `LLM_PROVIDER` | `true` et `bionic`, les noms utilisés par le backend existant |
   | `BIONIC_URL` | URL de base de l’API de ton modèle, accessible depuis Render. Copie l’URL complète indiquée par le fournisseur, sans ajouter `/chat/completions` |
   | `BIONIC_MODEL` | Identifiant du modèle servi par cette API |
   | `BIONIC_API_KEY` | Jeton d’accès à l’API du modèle, si nécessaire |

   Sur le sous-domaine Render, le kit lit automatiquement l’adresse publique fournie par la plateforme. Si tu branches ensuite un domaine personnalisé, ajoute `FRONTEND_ORIGIN=https://ton-domaine`. Si tu veux également accepter le sous-domaine Render, ajoute-le dans `EXTRA_FRONTEND_ORIGINS`.

5. Pour que le chatbot fonctionne quand ton PC est éteint, il lui faut un modèle disponible indépendamment. Deux possibilités conviennent au code actuel. Tu peux héberger ton modèle derrière une API compatible OpenAI accessible au backend, ou utiliser un service géré. Par exemple, pour essayer un Qwen hébergé sur Alibaba Cloud Model Studio, copie la base URL **OpenAI compatible** de ton espace et de ta région dans `BIONIC_URL`, saisis son jeton dans `BIONIC_API_KEY` et l’identifiant activé dans `BIONIC_MODEL` (par exemple `qwen-plus` si ton espace le propose). Ce choix envoie les messages du chat à ce fournisseur. L’adresse `127.0.0.1:1235` sur Render désigne le conteneur Render.
6. Lance le déploiement puis ouvre le sous-domaine HTTPS affiché par Render. Vérifie `/api/health`, l’inscription, la reconnexion, une demande au chatbot et une recherche d’hôtel en sandbox. La page de santé confirme le démarrage de l’API et la présence de certaines clés. Une recherche aboutie vérifie la communication avec le fournisseur.

### Paiements de test

Pour activer le parcours de réservation de test sur le nouveau site, renseigne dans Render les valeurs de test de `STRIPE_SECRET_KEY` et `STRIPE_PUBLISHABLE_KEY`. Ajoute `ENABLE_PAYMENT_CAPTURE=true` puis `ENABLE_DUFFEL_ORDERS=true` pour les vols et/ou `ENABLE_STAY_BOOKINGS=true` pour les hôtels. Pour la recherche seule, les paramètres par défaut conviennent.

Dans le tableau de bord Stripe, configure en environnement de test l’endpoint public `https://TON-DOMAINE/api/payments/webhook`. Le backend traite `payment_intent.amount_capturable_updated` et `payment_intent.payment_failed`. Copie le secret de signature de cet endpoint dans `STRIPE_WEBHOOK_SECRET`. Si tu utilises les événements Duffel, configure aussi `https://TON-DOMAINE/api/duffel/webhook` et `DUFFEL_WEBHOOK_SECRET`. Le lien « Mot de passe oublié » nécessite en plus les paramètres SMTP du projet.

[Créer un service Web Render](https://render.com/docs/web-services) · [Déployer un Dockerfile](https://render.com/docs/docker) · [Disques persistants](https://render.com/docs/disks) · [API Qwen compatible OpenAI](https://www.alibabacloud.com/help/en/model-studio/compatibility-of-openai-with-dashscope) · [Webhooks Stripe](https://docs.stripe.com/webhooks)
