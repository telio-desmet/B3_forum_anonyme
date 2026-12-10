import os
from contextlib import asynccontextmanager

import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field


def get_db_config() -> dict:
    return {
        "host": os.getenv("DB_HOST", "db"),
        "port": int(os.getenv("DB_PORT", "5432")),
        "dbname": os.getenv("DB_NAME", os.getenv("POSTGRES_DB", "forum")),
        "user": os.getenv("DB_USER", os.getenv("POSTGRES_USER", "forum")),
        "password": os.getenv("DB_PASSWORD", os.getenv("POSTGRES_PASSWORD", "forum")),
    }


def get_connection():
    return psycopg.connect(**get_db_config(), row_factory=dict_row)


def init_db() -> None:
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
    init_db()
    yield


app = FastAPI(
    title="Forum Anonyme API",
    description="API interne de gestion des messages du forum anonyme.",
    version="1.0.0",
    lifespan=lifespan,
)


class MessageCreate(BaseModel):
    author: str = Field(..., min_length=1, max_length=50)
    content: str = Field(..., min_length=1, max_length=2000)


class Message(BaseModel):
    id: int
    author: str
    content: str
    created_at: str


@app.get("/health")
def health():
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        return {"status": "ok", "database": "ok"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"database unavailable: {exc}")


@app.get("/messages", response_model=list[Message])
def list_messages():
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

    for row in rows:
        row["created_at"] = row["created_at"].isoformat()
    return rows


@app.post("/messages", response_model=Message, status_code=201)
def create_message(payload: MessageCreate):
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
