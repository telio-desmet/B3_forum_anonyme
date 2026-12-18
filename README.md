# B3 Forum Anonyme

Projet Docker (B3) : forum anonyme où les utilisateurs publient des messages avec un pseudonyme (sans compte ni connexion).

## Architecture

Le projet utilise Docker Compose avec 4 services :

- **db** : PostgreSQL, stocke les messages.
- **api** : API FastAPI (Python), gère la création et la lecture des messages.
- **thread** : interface web (port **80**) qui affiche les messages.
- **sender** : interface web (port **8080**) qui permet d’envoyer un message.

Contraintes respectées :
- `api` et `db` ne sont **pas exposés** à l’hôte (pas de `ports`).
- `thread` et `sender` appellent l’API côté serveur sur le réseau Docker interne (`http://api:8000`).
- `back_net` (interne) : réseau privé `api` <-> `db` uniquement.
- `front_net` : réseau `api` <-> `thread` <-> `sender` (les ports 80/8080 sont publiés pour l'accès utilisateur).
- Un volume `db_data` assure la persistance des messages.

```text
Navigateur -> localhost:80   (thread) --\
                                        -> api:8000 -> db:5432 -> volume db_data
Navigateur -> localhost:8080 (sender) --/
```

Schéma des flux :

```mermaid
flowchart TD
    T["Thread (Flask)<br/>localhost:80 · lecture"] -->|"GET /messages"| API
    S["Sender (Flask)<br/>localhost:8080 · envoi"] -->|"POST /messages"| API
    API["API FastAPI<br/>api:8000 · front_net<br/>validation + requêtes SQL paramétrées"]
    API -->|"SELECT / INSERT<br/>back_net (interne)"| DB["PostgreSQL<br/>db:5432<br/>table messages"]
    DB -->|"persistance"| VOL[("volume db_data")]

    classDef front fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e;
    classDef api fill:#ede9fe,stroke:#7c3aed,color:#4c1d95;
    classDef data fill:#dcfce7,stroke:#16a34a,color:#14532d;
    class T,S front;
    class API api;
    class DB,VOL data;
```

## API (FastAPI)

### Démarrage
L’API démarre avec :

```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

Au démarrage (`lifespan`), elle :
1. Lit la config DB depuis les variables d’environnement.
2. Se connecte à PostgreSQL.
3. Crée la table `messages` si elle n’existe pas (`CREATE TABLE IF NOT EXISTS`).

### Variables d’environnement

| Variable | Rôle | Défaut |
|---|---|---|
| `DB_HOST` | Hôte DB (nom du service Docker) | `db` |
| `DB_PORT` | Port PostgreSQL | `5432` |
| `DB_NAME` | Nom de la base | `forum` |
| `DB_USER` | Utilisateur | `forum` |
| `DB_PASSWORD` | Mot de passe | `forum` |

### Données

Table `messages` :

| Colonne | Type | Description |
|---|---|---|
| `id` | SERIAL | Identifiant unique |
| `author` | VARCHAR(50) | Pseudonyme |
| `content` | TEXT | Message |
| `created_at` | TIMESTAMPTZ | Date de création |

### Endpoints

#### `GET /health`
Vérifie que l’API et la DB répondent.

```json
{ "status": "ok", "database": "ok" }
```

#### `GET /messages`
Retourne les messages du plus récent au plus ancien.

```json
[
  {
    "id": 2,
    "author": "alice",
    "content": "Bonjour le forum !",
    "created_at": "2026-04-10T12:34:56.789000+00:00"
  }
]
```

#### `POST /messages`
Crée un message.

Requête :
```json
{ "author": "alice", "content": "Bonjour le forum !" }
```

- `author` et `content` sont obligatoires (non vides, tailles limitées).
- Réponse : `201` avec le message créé (`id`, `author`, `content`, `created_at`).
- Erreur de validation : `422`.
- L’insertion SQL est paramétrée (`%s`) pour éviter les injections SQL.

## Docker

### Dockerfiles
Chaque service développé (`api`, `thread`, `sender`) a son propre `Dockerfile` (image Python, installation des dépendances, lancement du serveur).

### Docker Compose
`docker-compose.yml` orchestre les 4 services :
- `db` : image `postgres:16-alpine` + volume `db_data` + healthcheck.
- `api` : build `./api`, connectée à `db` via `back_net`, exposée aux frontends via `front_net`.
- `thread` : build `./thread`, port `80:80`.
- `sender` : build `./sender`, port `8080:8080`.

## Lancement

Créer un fichier `.env` à partir de l’exemple :

```bash
cp .env.example .env
```

Puis démarrer :

```bash
docker compose up --build
```

Accès :
- Forum : http://localhost
- Envoi de message : http://localhost:8080
- API / DB : non exposées depuis l’hôte

## Commandes utiles

```bash
docker compose ps                # état des services / ports
docker compose logs -f api       # logs API
docker compose down              # arrêt (garde les données)
docker compose down -v           # arrêt + suppression du volume
```

## Vérifications

- Les messages envoyés via Sender apparaissent dans Thread.
- Après `docker compose down` puis `up`, les messages sont conservés (volume).
- `docker network inspect <projet>_back_net` montre seulement `api` et `db`.
- `docker network inspect <projet>_front_net` montre `api`, `thread`, `sender`.
