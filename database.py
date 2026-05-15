"""Работа с SQLite: сетка, типы поверхности, клетки."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


@dataclass(frozen=True)
class TerrainType:
    id: int
    code: str
    name: str
    cost_multiplier: float


@dataclass(frozen=True)
class GridMeta:
    id: int
    name: str
    width: int
    height: int


def connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    with SCHEMA_PATH.open(encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()


def ensure_default_terrains(conn: sqlite3.Connection) -> None:
    rows = [
        ("normal", "Обычная", 1.0),
        ("road", "Дорога", 0.7),
        ("sand", "Песок", 1.4),
        ("swamp", "Болото", 2.0),
        ("wall", "Препятствие (тип)", 999.0),
    ]
    for code, name, mult in rows:
        conn.execute(
            """
            INSERT OR IGNORE INTO terrain_types (code, name, cost_multiplier)
            VALUES (?, ?, ?)
            """,
            (code, name, mult),
        )
    conn.commit()


def terrain_map(conn: sqlite3.Connection) -> dict[str, TerrainType]:
    cur = conn.execute(
        "SELECT id, code, name, cost_multiplier FROM terrain_types ORDER BY id"
    )
    out: dict[str, TerrainType] = {}
    for r in cur:
        t = TerrainType(
            id=int(r["id"]),
            code=str(r["code"]),
            name=str(r["name"]),
            cost_multiplier=float(r["cost_multiplier"]),
        )
        out[t.code] = t
    return out


def create_grid(
    conn: sqlite3.Connection,
    name: str,
    width: int,
    height: int,
    default_terrain_code: str = "normal",
) -> int:
    terr = terrain_map(conn)
    if default_terrain_code not in terr:
        raise ValueError(f"Неизвестный тип поверхности: {default_terrain_code}")
    tid = terr[default_terrain_code].id
    conn.execute(
        "INSERT INTO grids (name, width, height) VALUES (?, ?, ?)",
        (name, width, height),
    )
    gid = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
    conn.executemany(
        """
        INSERT INTO cells (grid_id, x, y, terrain_type_id, passable)
        VALUES (?, ?, ?, ?, 1)
        """,
        [(gid, x, y, tid) for y in range(height) for x in range(width)],
    )
    conn.commit()
    return gid


def list_grids(conn: sqlite3.Connection) -> list[GridMeta]:
    cur = conn.execute(
        "SELECT id, name, width, height FROM grids ORDER BY id DESC"
    )
    return [
        GridMeta(
            id=int(r["id"]),
            name=str(r["name"]),
            width=int(r["width"]),
            height=int(r["height"]),
        )
        for r in cur
    ]


def load_grid(conn: sqlite3.Connection, grid_id: int) -> tuple[GridMeta, list[list[float]], list[list[bool]]]:
    r = conn.execute(
        "SELECT id, name, width, height FROM grids WHERE id = ?", (grid_id,)
    ).fetchone()
    if r is None:
        raise ValueError(f"Сетка id={grid_id} не найдена")
    meta = GridMeta(
        id=int(r["id"]),
        name=str(r["name"]),
        width=int(r["width"]),
        height=int(r["height"]),
    )
    cur = conn.execute(
        """
        SELECT c.x, c.y, c.passable, t.cost_multiplier
        FROM cells c
        JOIN terrain_types t ON t.id = c.terrain_type_id
        WHERE c.grid_id = ?
        """,
        (grid_id,),
    )
    mult: list[list[float]] = [
        [1.0] * meta.width for _ in range(meta.height)
    ]
    pas: list[list[bool]] = [
        [True] * meta.width for _ in range(meta.height)
    ]
    for row in cur:
        x, y = int(row["x"]), int(row["y"])
        pas[y][x] = bool(row["passable"])
        mult[y][x] = float(row["cost_multiplier"])
    return meta, mult, pas


def set_cell_passable(
    conn: sqlite3.Connection, grid_id: int, x: int, y: int, passable: bool
) -> None:
    conn.execute(
        """
        UPDATE cells SET passable = ?
        WHERE grid_id = ? AND x = ? AND y = ?
        """,
        (1 if passable else 0, grid_id, x, y),
    )
    conn.commit()


def set_cell_terrain(
    conn: sqlite3.Connection, grid_id: int, x: int, y: int, terrain_code: str
) -> None:
    terr = terrain_map(conn)
    if terrain_code not in terr:
        raise ValueError(terrain_code)
    tid = terr[terrain_code].id
    conn.execute(
        """
        UPDATE cells SET terrain_type_id = ?
        WHERE grid_id = ? AND x = ? AND y = ?
        """,
        (tid, grid_id, x, y),
    )
    conn.commit()


def export_cells_for_grid(conn: sqlite3.Connection, grid_id: int) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            """
            SELECT c.x, c.y, c.passable, t.code AS terrain_code
            FROM cells c
            JOIN terrain_types t ON t.id = c.terrain_type_id
            WHERE c.grid_id = ?
            ORDER BY y, x
            """,
            (grid_id,),
        )
    )


def reset_grid_cells(
    conn: sqlite3.Connection,
    grid_id: int,
    terrain_code: str = "normal",
) -> None:
    """Все клетки сетки: один тип поверхности и проходимость (снятие препятствий)."""
    terr = terrain_map(conn)
    if terrain_code not in terr:
        raise ValueError(terrain_code)
    tid = terr[terrain_code].id
    conn.execute(
        """
        UPDATE cells SET terrain_type_id = ?, passable = 1
        WHERE grid_id = ?
        """,
        (tid, grid_id),
    )
    conn.commit()


def open_or_create_db(path: str | Path) -> sqlite3.Connection:
    p = Path(path)
    exists = p.exists()
    conn = connect(p)
    if not exists:
        init_schema(conn)
        ensure_default_terrains(conn)
    else:
        init_schema(conn)  # idempotent CREATE IF NOT EXISTS
        ensure_default_terrains(conn)
    return conn
