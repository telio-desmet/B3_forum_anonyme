# B3 Forum Anonyme

Projet Docker (B3) : forum anonyme permettant de publier des messages sous pseudonyme.
Aucun système de compte/connexion : l'utilisateur choisit un pseudonyme à chaque message.

## Architecture (cible du projet)

Le projet est composé de 4 services orchestrés par Docker Compose :

- **api** : API interne qui gère la création et la lecture des messages.
- **db** : base PostgreSQL qui stocke les messages.
- **thread** : service web (port 80) qui affiche les messages en consommant l'API.
- **sender** : service web (port 8080) qui permet d'écrire un message en consommant l'API.

Contraintes réseau importantes :
- L'**API** n'est **pas exposée** sur la machine hôte (aucun `ports:`). Elle est uniquement sur des réseaux Docker internes.
- La **DB** est sur un réseau privé dédié `db_net` partagé **uniquement** avec l'API. `thread` et `sender` ne peuvent pas y accéder.
- `thread` et `sender` communiquent avec l'API via le réseau interne `front_net`.

## API — fonctionnement complet

L'API est développée en **Python** avec **FastAPI** (`api/main.py`). Elle expose une API JSON
consommée par les services `thread` et `sender` (et jamais directement par le navigateur de l'utilisateur).

### 1. Démarrage

Au lancement du conteneur, la commande exécutée est :

```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

- `0.0.0.0` : l'API écoute sur toutes les interfaces du conteneur, ce qui permet aux autres
  conteneurs du même réseau Docker de l'appeler (via `http://api:8000`).
- `8000` : port d'écoute **interne** au réseau Docker (non publié sur l'hôte).

FastAPI possède une phase de *lifespan* (démarrage) qui appelle `init_db()` :

1. L'API lit la configuration de la base dans les variables d'environnement.
2. Elle ouvre une connexion PostgreSQL.
3. Elle crée la table `messages` si elle n'existe pas encore (`CREATE TABLE IF NOT EXISTS`).
4. L'API est prête à recevoir des requêtes.

Cela permet d'initialiser automatiquement la base au premier démarrage (et de ne rien casser
aux démarrages suivants).

### 2. Connexion à la base de données

La connexion PostgreSQL est configurée via des variables d'environnement (injectées par Docker
Compose) :

| Variable       | Rôle                                      | Valeur par défaut |
|----------------|-------------------------------------------|-------------------|
| `DB_HOST`      | Hôte de la base (nom du service Docker)   | `db`              |
| `DB_PORT`      | Port PostgreSQL                            | `5432`            |
| `DB_NAME`      | Nom de la base                            | `forum`           |
| `DB_USER`      | Utilisateur PostgreSQL                     | `forum`           |
| `DB_PASSWORD`  | Mot de passe PostgreSQL                    | `forum`           |

En Docker Compose, `DB_HOST=db` fonctionne car Docker fournit une résolution DNS interne :
le nom du service `db` correspond à l'adresse du conteneur PostgreSQL sur le réseau `back_net`.

> Les identifiants ne sont pas écrits en dur dans le code : ils sont fournis par l'environnement.

### 3. Modèle de données

Table `messages` :

| Colonne      | Type           | Détail                                      |
|--------------|----------------|---------------------------------------------|
| `id`         | `SERIAL`       | Identifiant unique auto-incrémenté (clé primaire) |
| `author`     | `VARCHAR(50)`  | Pseudonyme de l'auteur (obligatoire)        |
| `content`    | `TEXT`         | Contenu du message (obligatoire)            |
| `created_at` | `TIMESTAMPTZ`  | Date/heure de création (défaut : `NOW()`)   |

### 4. Endpoints

#### `GET /health`
Vérifie que l'API fonctionne et que la base est joignable.

- **Réponse 200** :
```json
{
  "status": "ok",
  "database": "ok"
}
```
- **Réponse 503** : la base est indisponible (détail dans `detail`).

Utilité : permet de diagnostiquer l'état du service (et peut servir de healthcheck).

#### `GET /messages`
Retourne la liste des messages du forum, du **plus récent au plus ancien**.

- **Requête** : aucune donnée attendue.
- **Réponse 200** (exemple) :
```json
[
  {
    "id": 2,
    "author": "alice",
    "content": "Bonjour le forum !",
    "created_at": "2026-04-10T12:34:56.789000+00:00"
  },
  {
    "id": 1,
    "author": "bob",
    "content": "Premier message",
    "created_at": "2026-04-10T12:30:00.000000+00:00"
  }
]
```

Ce que fait l'API :
1. Ouvre une connexion à la base.
2. Exécute `SELECT id, author, content, created_at FROM messages ORDER BY created_at DESC, id DESC`.
3. Convertit les dates en ISO 8601 (format JSON standard).
4. Renvoie la liste.

#### `POST /messages`
Crée un nouveau message.

- **Requête** (JSON) :
```json
{
  "author": "alice",
  "content": "Bonjour le forum !"
}
```

- **Règles de validation** :
  - `author` : obligatoire, 1 à 50 caractères (espaces autour retirés).
  - `content` : obligatoire, 1 à 2000 caractères (espaces autour retirés).
  - un champ vide (ou composé d'espaces) est refusé.

- **Réponse 201** (message créé) :
```json
{
  "id": 3,
  "author": "alice",
  "content": "Bonjour le forum !",
  "created_at": "2026-04-10T12:40:00.000000+00:00"
}
```

- **Réponse 422** : données invalides (champ manquant / trop long / vide).

Ce que fait l'API :
1. Valide le corps JSON avec Pydantic (`MessageCreate`).
2. Nettoie les champs (`strip`).
3. Insère le message en base (`INSERT ... RETURNING ...`) avec des paramètres SQL (`%s`)
   pour éviter les injections SQL.
4. Valide la transaction (`commit`).
5. Renvoie le message créé avec son `id` et sa date.

### 5. Résumé du flux (vue d'ensemble)

```text
Sender/Thread  --(requête HTTP sur le réseau Docker front_net)-->  API (FastAPI, :8000)
                                                                     |
                                                                     | (SQL sur back_net)
                                                                     v
                                                                PostgreSQL (db:5432)
                                                                     |
                                                                     v
                                                              volume db_data (persistance)
```

- L'utilisateur ne parle **jamais** directement à l'API.
- `thread` appelle `GET /messages` pour afficher le forum.
- `sender` appelle `POST /messages` pour publier un message.
- L'API est la seule à accéder à la base.

### 6. Fichiers de l'API

```text
api/
├── Dockerfile         # recette de construction de l'image
├── .dockerignore      # fichiers exclus du build Docker
├── requirements.txt   # dépendances Python
└── main.py            # code de l'API (endpoints + accès DB)
```

### 7. Dockerfile de l'API (explication)

```dockerfile
FROM python:3.12-slim          # image de base légère avec Python
WORKDIR /app                   # dossier de travail dans le conteneur
COPY requirements.txt .        # copie de la liste de dépendances
RUN pip install --no-cache-dir -r requirements.txt  # installation des dépendances
COPY main.py .                 # copie du code
EXPOSE 8000                    # port interne (documentation)
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

- `RUN` s'exécute à la **construction** de l'image.
- `CMD` s'exécute au **démarrage** du conteneur.

## Lancer le projet (quand le docker-compose sera en place)

```bash
# Construire les images et démarrer tous les services
docker compose up --build

# (ou en arrière-plan)
docker compose up --build -d
```

Services attendus :
- Forum (lecture) : http://localhost
- Envoi de message : http://localhost:8080
- API : non exposée (accessible uniquement entre conteneurs)
- DB : non exposée (accessible uniquement par l'API)

Commandes utiles :

```bash
docker compose ps                # état des conteneurs
docker compose logs -f api       # logs de l'API
docker compose down              # arrêt (conserve les données)
docker compose down -v           # arrêt + suppression du volume (efface les messages)
```
