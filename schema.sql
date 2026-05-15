-- Схема БД: типы поверхности, сетка клеток, препятствия (непроходимые клетки)

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS terrain_types (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    -- Множитель стоимости входа в клетку (1.0 = норма, >1 тяжёлая местность)
    cost_multiplier REAL NOT NULL DEFAULT 1.0 CHECK (cost_multiplier > 0)
);

CREATE TABLE IF NOT EXISTS grids (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    width INTEGER NOT NULL CHECK (width > 0),
    height INTEGER NOT NULL CHECK (height > 0),
    created_at TEXT DEFAULT (datetime('now'))
);

-- Клетка: координаты (0..width-1, 0..height-1), тип поверхности, проходимость
CREATE TABLE IF NOT EXISTS cells (
    grid_id INTEGER NOT NULL REFERENCES grids(id) ON DELETE CASCADE,
    x INTEGER NOT NULL CHECK (x >= 0),
    y INTEGER NOT NULL CHECK (y >= 0),
    terrain_type_id INTEGER NOT NULL REFERENCES terrain_types(id),
    passable INTEGER NOT NULL DEFAULT 1 CHECK (passable IN (0, 1)),
    PRIMARY KEY (grid_id, x, y)
);

CREATE INDEX IF NOT EXISTS idx_cells_grid ON cells(grid_id);
