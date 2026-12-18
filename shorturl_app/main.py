from contextlib import asynccontextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
import secrets
import sqlite3
import string

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, HttpUrl

DB_PATH = Path(os.getenv("DB_PATH", "/app/data/shorturl.db"))
SHORT_ID_LENGTH = 6
ALPHABET = string.ascii_letters + string.digits


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS urls (
                short_id TEXT PRIMARY KEY,
                full_url TEXT NOT NULL,
                clicks INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def generate_short_id(length: int = SHORT_ID_LENGTH) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Short URL Service", lifespan=lifespan)


class ShortenRequest(BaseModel):
    url: HttpUrl


class ShortenResponse(BaseModel):
    short_id: str
    short_url: str
    full_url: str


class UrlStatsResponse(BaseModel):
    short_id: str
    full_url: str
    clicks: int
    created_at: str


@app.post("/shorten", response_model=ShortenResponse, status_code=status.HTTP_201_CREATED)
def shorten_url(payload: ShortenRequest, request: Request) -> ShortenResponse:
    full_url = str(payload.url)
    created_at = datetime.now(timezone.utc).isoformat()

    with get_connection() as conn:
        for _ in range(10):
            short_id = generate_short_id()
            try:
                conn.execute(
                    "INSERT INTO urls (short_id, full_url, clicks, created_at) VALUES (?, ?, 0, ?)",
                    (short_id, full_url, created_at),
                )
                conn.commit()
                break
            except sqlite3.IntegrityError:
                continue
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not generate unique short_id",
            )

    base_url = str(request.base_url).rstrip("/")
    return ShortenResponse(
        short_id=short_id,
        short_url=f"{base_url}/{short_id}",
        full_url=full_url,
    )


@app.get("/stats/{short_id}", response_model=UrlStatsResponse)
def get_url_stats(short_id: str) -> UrlStatsResponse:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT short_id, full_url, clicks, created_at FROM urls WHERE short_id = ?",
            (short_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Short URL not found")
    return UrlStatsResponse(
        short_id=row["short_id"],
        full_url=row["full_url"],
        clicks=row["clicks"],
        created_at=row["created_at"],
    )


@app.get("/{short_id}")
def redirect_to_full_url(short_id: str) -> RedirectResponse:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT full_url FROM urls WHERE short_id = ?",
            (short_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Short URL not found")
        conn.execute(
            "UPDATE urls SET clicks = clicks + 1 WHERE short_id = ?",
            (short_id,),
        )
        conn.commit()
        full_url = row["full_url"]
    return RedirectResponse(url=full_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
