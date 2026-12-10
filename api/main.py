import os
from contextlib import asynccontextmanager

import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field


def get_db_config() -> dict:
    """Lit la configuration de la base depuis les variables d'environnement.

    Ces variables sont injectées par Docker Compose (ou un fichier .env).
    On évite de hardcoder les identifiants dans le code.
    """
    return {
        "host": os.getenv("DB_HOST", "db"),
        "port": int(os.getenv("DB_PORT", "5432")),
        "dbname": os.getenv("DB_NAME", os.getenv("POSTGRES_DB", "forum")),
        "user": os.getenv("DB_USER", os.getenv("POSTGRES_USER", "forum")),
        "password": os.getenv("DB_PASSWORD", os.getenv("POSTGRES_PASSWORD", "forum")),
    }


def get_connection():
    """Ouvre une connexion PostgreSQL."""
    return psycopg.connect(**get_db_config(), row_factory=dict_row)


def init_db() -> None:
    """Crée la table des messages si elle n'existe pas encore.

    Exécuté au démarrage de l'API pour que la base soit prête à l'emploi.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id SERIAL PRIMARY KEY,
                    author VARCHAR(50) NOT NULL,
                    content TEXT NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
        conn.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Code exécuté au démarrage du conteneur API
    init_db()
    yield
    # (rien de particulier à faire à l'arrêt)


app = FastAPI(
    title="Forum Anonyme API",
    description="API interne de gestion des messages du forum anonyme.",
    version="1.0.0",
    lifespan=lifespan,
)


class MessageCreate(BaseModel):
    """Corps attendu pour la création d'un message."""

    author: str = Field(..., min_length=1, max_length=50, description="Pseudonyme de l'auteur")
    content: str = Field(..., min_length=1, max_length=2000, description="Contenu du message")


class Message(BaseModel):
    """Représentation d'un message renvoyé par l'API."""

    id: int
    author: str
    content: str
    created_at: str


@app.get("/health")
def health():
    """Vérifie que l'API tourne et que la base est joignable."""
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        return {"status": "ok", "database": "ok"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"database unavailable: {exc}")


@app.get("/messages", response_model=list[Message])
def list_messages():
    """Retourne la liste des messages, du plus récent au plus ancien."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, author, content, created_at
                FROM messages
                ORDER BY created_at DESC, id DESC
                """
            )
            rows = cur.fetchall()

    # Conversion de la date en chaîne ISO pour un JSON propre/stable
    for row in rows:
        row["created_at"] = row["created_at"].isoformat()
    return rows


@app.post("/messages", response_model=Message, status_code=201)
def create_message(payload: MessageCreate):
    """Crée un nouveau message dans le forum."""
    author = payload.author.strip()
    content = payload.content.strip()

    if not author:
        raise HTTPException(status_code=422, detail="author must not be empty")
    if not content:
        raise HTTPException(status_code=422, detail="content must not be empty")

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO messages (author, content)
                VALUES (%s, %s)
                RETURNING id, author, content, created_at
                """,
                (author, content),
            )
            row = cur.fetchone()
        conn.commit()

    row["created_at"] = row["created_at"].isoformat()
    return row
