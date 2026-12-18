from contextlib import asynccontextmanager
import os
from pathlib import Path
import sqlite3
from typing import List, Optional

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field

DB_PATH = Path(os.getenv("DB_PATH", "/app/data/todo.db"))


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                completed BOOLEAN NOT NULL DEFAULT 0
            )
            """
        )
        conn.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="ToDo Service", lifespan=lifespan)


class ItemCreate(BaseModel):
    title: str = Field(..., min_length=1)
    description: Optional[str] = None
    completed: bool = False


class ItemUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1)
    description: Optional[str] = None
    completed: Optional[bool] = None


class ItemResponse(BaseModel):
    id: int
    title: str
    description: Optional[str] = None
    completed: bool


def row_to_item(row: sqlite3.Row) -> ItemResponse:
    return ItemResponse(
        id=row["id"],
        title=row["title"],
        description=row["description"],
        completed=bool(row["completed"]),
    )


@app.post("/items", response_model=ItemResponse, status_code=status.HTTP_201_CREATED)
def create_item(item: ItemCreate) -> ItemResponse:
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO items (title, description, completed) VALUES (?, ?, ?)",
            (item.title, item.description, int(item.completed)),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, title, description, completed FROM items WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
    return row_to_item(row)


@app.get("/items", response_model=List[ItemResponse])
def list_items() -> List[ItemResponse]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, title, description, completed FROM items ORDER BY id ASC"
        ).fetchall()
    return [row_to_item(row) for row in rows]


@app.get("/items/{item_id}", response_model=ItemResponse)
def get_item(item_id: int) -> ItemResponse:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, title, description, completed FROM items WHERE id = ?",
            (item_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
    return row_to_item(row)


@app.put("/items/{item_id}", response_model=ItemResponse)
def update_item(item_id: int, item: ItemUpdate) -> ItemResponse:
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id, title, description, completed FROM items WHERE id = ?",
            (item_id,),
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")

        update_data = item.model_dump(exclude_unset=True)
        new_title = update_data.get("title", existing["title"])
        new_description = update_data.get("description", existing["description"])
        new_completed = (
            int(update_data["completed"])
            if "completed" in update_data
            else existing["completed"]
        )

        conn.execute(
            "UPDATE items SET title = ?, description = ?, completed = ? WHERE id = ?",
            (new_title, new_description, new_completed, item_id),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT id, title, description, completed FROM items WHERE id = ?",
            (item_id,),
        ).fetchone()
    return row_to_item(updated)


@app.delete("/items/{item_id}", status_code=status.HTTP_200_OK)
def delete_item(item_id: int) -> dict:
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
        conn.commit()
    if cursor.rowcount == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
    return {"detail": "Item deleted", "id": item_id}
