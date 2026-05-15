"""Графический интерфейс: сетка, старт/финиш, поиск пути, масштаб, анимация."""

from __future__ import annotations

import sqlite3
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

import database as db
import pathfinder as pf


TERRAIN_COLORS = {
    "normal": "#c8e6c9",
    "road": "#9e9e9e",
    "sand": "#ffe0b2",
    "swamp": "#4db6ac",
    "wall": "#424242",
}


class GridCanvas(ttk.Frame):
    def __init__(self, master: tk.Misc, on_cell_click, **kw):
        super().__init__(master, **kw)
        self._on_cell_click = on_cell_click
        self.canvas = tk.Canvas(self, background="#263238", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self._cv_w = 0
        self._cv_h = 0

        def _on_cv_config(e: tk.Event) -> None:
            if e.width == self._cv_w and e.height == self._cv_h:
                return
            self._cv_w, self._cv_h = e.width, e.height
            self.redraw_all()

        self.canvas.bind("<Configure>", _on_cv_config)

        self.canvas.bind("<Button-1>", self._click)
        self.canvas.bind("<Button-3>", self._click)
        self.canvas.bind("<MouseWheel>", self._wheel)  # Windows
        self.canvas.bind("<Button-4>", self._wheel_linux)
        self.canvas.bind("<Button-5>", self._wheel_linux)
        self.canvas.bind("<B2-Motion>", self._pan_move)
        self.canvas.bind("<Button-2>", self._pan_start)
        self.canvas.bind("<ButtonRelease-2>", self._pan_end)

        self._pan_last: tuple[int, int] | None = None
        self.cell_px = 22.0
        self.ox = 0.0
        self.oy = 0.0
        self.width_cells = 0
        self.height_cells = 0
        self.mult: list[list[float]] = []
        self.passable: list[list[bool]] = []
        self.start: tuple[int, int] | None = None
        self.goal: tuple[int, int] | None = None
        self.visited: set[tuple[int, int]] = set()
        self.path: list[tuple[int, int]] = []
        self.terrain_codes: list[list[str]] | None = None

    def set_grid(
        self,
        w: int,
        h: int,
        mult: list[list[float]],
        pas: list[list[bool]],
        codes: list[list[str]] | None = None,
    ) -> None:
        self.width_cells = w
        self.height_cells = h
        self.mult = mult
        self.passable = pas
        self.terrain_codes = codes
        self.visited.clear()
        self.path.clear()
        self._fit_view()

    def _fit_view(self) -> None:
        cw = self.canvas.winfo_width() or 800
        ch = self.canvas.winfo_height() or 600
        if self.width_cells and self.height_cells:
            self.cell_px = min(cw / self.width_cells, ch / self.height_cells, 48.0)
            self.cell_px = max(self.cell_px, 4.0)
        self.ox = 8.0
        self.oy = 8.0
        self.redraw_all()

    def set_markers(self, start: tuple[int, int] | None, goal: tuple[int, int] | None) -> None:
        self.start = start
        self.goal = goal
        self.redraw_all()

    def set_visual(self, visited: set[tuple[int, int]], path: list[tuple[int, int]]) -> None:
        self.visited = visited
        self.path = path
        self.redraw_all()

    def clear_visual(self) -> None:
        self.visited.clear()
        self.path.clear()
        self.redraw_all()

    def _cell_at_screen(self, sx: float, sy: float) -> tuple[int, int] | None:
        wx = sx - self.ox
        wy = sy - self.oy
        if wx < 0 or wy < 0:
            return None
        x = int(wx // self.cell_px)
        y = int(wy // self.cell_px)
        if 0 <= x < self.width_cells and 0 <= y < self.height_cells:
            return x, y
        return None

    def _click(self, e: tk.Event) -> None:
        cid = self._cell_at_screen(e.x, e.y)
        if cid is None:
            return
        btn = 1 if e.num == 1 else 3
        self._on_cell_click(cid[0], cid[1], btn)

    def _wheel(self, e: tk.Event) -> None:
        if self.width_cells == 0:
            return
        delta = 1.1 if e.delta > 0 else 1 / 1.1
        self._zoom_at(e.x, e.y, delta)

    def _wheel_linux(self, e: tk.Event) -> None:
        if self.width_cells == 0:
            return
        delta = 1.1 if e.num == 4 else 1 / 1.1
        self._zoom_at(e.x, e.y, delta)

    def _zoom_at(self, sx: float, sy: float, factor: float) -> None:
        before = self._cell_at_screen(sx, sy)
        self.cell_px = min(128.0, max(3.0, self.cell_px * factor))
        if before is not None:
            after = self._cell_at_screen(sx, sy)
            if after is not None:
                dx = after[0] - before[0]
                dy = after[1] - before[1]
                self.ox -= dx * self.cell_px
                self.oy -= dy * self.cell_px
        self.redraw_all()

    def _pan_start(self, e: tk.Event) -> None:
        self._pan_last = (e.x, e.y)

    def _pan_end(self, e: tk.Event) -> None:
        self._pan_last = None

    def _pan_move(self, e: tk.Event) -> None:
        if self._pan_last is None:
            return
        lx, ly = self._pan_last
        self.ox += e.x - lx
        self.oy += e.y - ly
        self._pan_last = (e.x, e.y)
        self.redraw_all()

    def redraw_all(self) -> None:
        self.canvas.delete("all")
        if self.width_cells == 0:
            return

        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())

        min_x = int((0 - self.ox) // self.cell_px) - 1
        max_x = int((cw - self.ox) // self.cell_px) + 2
        min_y = int((0 - self.oy) // self.cell_px) - 1
        max_y = int((ch - self.oy) // self.cell_px) + 2
        min_x = max(0, min_x)
        max_x = min(self.width_cells - 1, max_x)
        min_y = max(0, min_y)
        max_y = min(self.height_cells - 1, max_y)

        margin = 2
        for y in range(min_y, max_y + 1):
            for x in range(min_x, max_x + 1):
                x0 = self.ox + x * self.cell_px + margin
                y0 = self.oy + y * self.cell_px + margin
                x1 = x0 + self.cell_px - 2 * margin
                y1 = y0 + self.cell_px - 2 * margin
                code = None
                if self.terrain_codes:
                    code = self.terrain_codes[y][x]
                base = TERRAIN_COLORS.get(code or "normal", "#cfd8dc")
                if not self.passable[y][x]:
                    fill = "#212121"
                elif (x, y) in self.path:
                    fill = "#ff5252"
                elif (x, y) in self.visited:
                    fill = "#5c6bc0"
                else:
                    m = self.mult[y][x]
                    if m > 5:
                        fill = "#212121"
                    else:
                        fill = base
                self.canvas.create_rectangle(x0, y0, x1, y1, fill=fill, outline="#37474f", width=1, tags="cell")

        def mark(cx: int, cy: int, color: str, label: str) -> None:
            x0 = self.ox + cx * self.cell_px + self.cell_px * 0.25
            y0 = self.oy + cy * self.cell_px + self.cell_px * 0.25
            x1 = x0 + self.cell_px * 0.5
            y1 = y0 + self.cell_px * 0.5
            self.canvas.create_oval(x0, y0, x1, y1, fill=color, outline="white", width=2, tags="marker")
            self.canvas.create_text(
                (x0 + x1) / 2,
                (y0 + y1) / 2,
                text=label,
                fill="white",
                font=("Segoe UI", max(7, int(self.cell_px * 0.25))),
                tags="marker",
            )

        if self.start is not None and self.passable[self.start[1]][self.start[0]]:
            if min_x <= self.start[0] <= max_x and min_y <= self.start[1] <= max_y:
                mark(self.start[0], self.start[1], "#2e7d32", "A")
        if self.goal is not None and self.passable[self.goal[1]][self.goal[0]]:
            if min_x <= self.goal[0] <= max_x and min_y <= self.goal[1] <= max_y:
                mark(self.goal[0], self.goal[1], "#c62828", "B")


class MainApp(ttk.Frame):
    def __init__(self, master: tk.Tk):
        super().__init__(master, padding=6)
        self.master.title("Кратчайший путь — волна Дейкстры на сетке (SQLite)")
        self.pack(fill="both", expand=True)

        self.conn: sqlite3.Connection | None = None
        self.db_path: Path | None = None
        self.grid_id: int | None = None
        self.meta: db.GridMeta | None = None
        self.mult: list[list[float]] = []
        self.passable: list[list[bool]] = []
        self.codes: list[list[str]] | None = None
        self.start: tuple[int, int] | None = None
        self.goal: tuple[int, int] | None = None
        self.mode = tk.StringVar(value="start")
        self.anim_steps_per_tick = tk.IntVar(value=400)
        self._visited_order: list[tuple[int, int]] = []
        self._anim_after: str | None = None
        self._anim_idx = 0
        self._last_path: list[tuple[int, int]] = []
        self._last_cost: float | None = None

        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 6))

        ttk.Button(top, text="Открыть БД…", command=self.open_db).pack(side="left", padx=2)
        ttk.Button(top, text="Новая БД…", command=self.new_db).pack(side="left", padx=2)
        ttk.Label(top, text="Сетка:").pack(side="left", padx=(12, 2))
        self.grid_combo = ttk.Combobox(top, width=40, state="readonly")
        self.grid_combo.pack(side="left", padx=2)
        self.grid_combo.bind("<<ComboboxSelected>>", self.on_grid_selected)

        ttk.Button(top, text="Новая сетка…", command=self.new_grid_dialog).pack(side="left", padx=8)

        row2 = ttk.Frame(self)
        row2.pack(fill="x", pady=4)
        ttk.Label(row2, text="Режим клика:").pack(side="left")
        for val, lab in (
            ("start", "Старт (ЛКМ / ПКМ — цель)"),
            ("goal", "Цель (ЛКМ)"),
            ("toggle", "Препятствие"),
            ("terrain", "Поверхность"),
        ):
            ttk.Radiobutton(row2, text=lab, value=val, variable=self.mode).pack(side="left", padx=4)

        ttk.Label(row2, text="Тип:").pack(side="left", padx=(16, 2))
        self.terrain_pick = ttk.Combobox(row2, width=12, state="readonly")
        self.terrain_pick.pack(side="left")

        row3 = ttk.Frame(self)
        row3.pack(fill="x", pady=4)
        ttk.Button(row3, text="Найти путь", command=self.run_search).pack(side="left", padx=2)
        ttk.Button(row3, text="Сброс визуализации", command=self.clear_viz).pack(side="left", padx=2)
        ttk.Button(
            row3,
            text="Очистить поверхности и препятствия",
            command=self.reset_all_cells,
        ).pack(side="left", padx=2)
        ttk.Button(row3, text="Подогнать масштаб", command=self.fit).pack(side="left", padx=2)
        ttk.Label(row3, text="Кадр анимации: клеток/тик").pack(side="left", padx=(16, 2))
        ttk.Spinbox(row3, from_=1, to=50000, textvariable=self.anim_steps_per_tick, width=8).pack(
            side="left"
        )
        ttk.Label(row3, text="(колёсико — масштаб, средняя кнопка — сдвиг)").pack(side="left", padx=12)

        self.status = tk.StringVar(value="Откройте или создайте файл SQLite.")
        ttk.Label(self, textvariable=self.status, relief="sunken").pack(fill="x", pady=(4, 0))

        self.grid_canvas = GridCanvas(self, on_cell_click=self.on_cell_click)
        self.grid_canvas.pack(fill="both", expand=True)

        self.master.bind("<Configure>", self._on_resize)

    def _on_resize(self, _e: tk.Event) -> None:
        pass

    def fit(self) -> None:
        self.grid_canvas._fit_view()

    def reset_all_cells(self) -> None:
        if not self.conn or self.grid_id is None:
            messagebox.showwarning("Сброс", "Откройте базу и выберите сетку.")
            return
        if not messagebox.askyesno(
            "Сброс сетки",
            "Все клетки станут проходимыми, тип поверхности — «normal» (обычная).\n"
            "Продолжить?",
            parent=self.master,
        ):
            return
        db.reset_grid_cells(self.conn, self.grid_id)
        self.clear_viz()
        self._load_grid_data()
        self.grid_canvas.set_markers(self.start, self.goal)
        self.status.set("Сетка очищена: обычная поверхность, без препятствий.")

    def open_db(self) -> None:
        p = filedialog.askopenfilename(filetypes=[("SQLite", "*.sqlite;*.db"), ("Все", "*.*")])
        if not p:
            return
        self._open_db_path(Path(p))

    def new_db(self) -> None:
        p = filedialog.asksaveasfilename(
            defaultextension=".sqlite",
            filetypes=[("SQLite", "*.sqlite")],
            initialfile="grids.sqlite",
        )
        if not p:
            return
        path = Path(p)
        if path.exists():
            path.unlink()
        self._open_db_path(path)

    def _open_db_path(self, path: Path) -> None:
        if self.conn:
            self.conn.close()
        self.conn = db.open_or_create_db(path)
        self.db_path = path
        self._refresh_grids_combo()
        self.status.set(f"БД: {path}")

    def _refresh_grids_combo(self) -> None:
        if not self.conn:
            self.grid_combo["values"] = ()
            return
        grids = db.list_grids(self.conn)
        vals = [f"{g.id}: {g.name} ({g.width}×{g.height})" for g in grids]
        self.grid_combo["values"] = vals
        terrs = db.terrain_map(self.conn)
        self.terrain_pick["values"] = list(terrs.keys())
        if terrs:
            self.terrain_pick.current(0)
        if vals:
            self.grid_combo.current(0)
            self.on_grid_selected()

    def new_grid_dialog(self) -> None:
        if not self.conn:
            messagebox.showwarning("Нет БД", "Сначала откройте или создайте базу данных.")
            return
        name = simpledialog.askstring("Новая сетка", "Имя сетки:", parent=self.master)
        if not name:
            return
        w = simpledialog.askinteger("Ширина", "Ширина (клеток):", parent=self.master, minvalue=1, maxvalue=4000)
        h = simpledialog.askinteger("Высота", "Высота (клеток):", parent=self.master, minvalue=1, maxvalue=4000)
        if not w or not h:
            return
        gid = db.create_grid(self.conn, name, w, h)
        self._refresh_grids_combo()
        # выбрать созданную
        for i, s in enumerate(self.grid_combo["values"]):
            if s.startswith(f"{gid}:"):
                self.grid_combo.current(i)
                break
        self.on_grid_selected()
        self.status.set(f"Создана сетка id={gid}")

    def on_grid_selected(self, _e: tk.Event | None = None) -> None:
        if not self.conn:
            return
        sel = self.grid_combo.get()
        if not sel:
            return
        gid = int(sel.split(":", 1)[0])
        self.grid_id = gid
        self._load_grid_data()
        self.start = None
        self.goal = None
        self.clear_viz()
        self.grid_canvas.set_markers(self.start, self.goal)

    def _load_grid_data(self) -> None:
        assert self.conn and self.grid_id is not None
        meta, mult, pas = db.load_grid(self.conn, self.grid_id)
        self.meta = meta
        self.mult = mult
        self.passable = pas
        rows = db.export_cells_for_grid(self.conn, self.grid_id)
        codes = [["normal"] * meta.width for _ in range(meta.height)]
        for r in rows:
            codes[int(r["y"])][int(r["x"])] = str(r["terrain_code"])
        self.codes = codes
        self.grid_canvas.set_grid(meta.width, meta.height, mult, pas, codes)
        self.grid_canvas.set_markers(self.start, self.goal)
        self.status.set(f"{meta.name} — {meta.width}×{meta.height} клеток")

    def on_cell_click(self, x: int, y: int, button: int) -> None:
        if not self.conn or self.grid_id is None:
            return
        m = self.mode.get()
        if button == 3 and m == "start":
            m = "goal"
        if m == "start":
            if not self.passable[y][x]:
                messagebox.showinfo("Старт", "Нельзя выбрать непроходимую клетку как старт.")
                return
            self.start = (x, y)
        elif m == "goal":
            if not self.passable[y][x]:
                messagebox.showinfo("Цель", "Нельзя выбрать непроходимую клетку как цель.")
                return
            self.goal = (x, y)
        elif m == "toggle":
            self.passable[y][x] = not self.passable[y][x]
            db.set_cell_passable(self.conn, self.grid_id, x, y, self.passable[y][x])
            if self.start == (x, y) and not self.passable[y][x]:
                self.start = None
            if self.goal == (x, y) and not self.passable[y][x]:
                self.goal = None
        elif m == "terrain":
            code = self.terrain_pick.get()
            if not code:
                return
            prev = self.codes[y][x] if self.codes else "normal"
            db.set_cell_terrain(self.conn, self.grid_id, x, y, code)
            if code == "wall":
                db.set_cell_passable(self.conn, self.grid_id, x, y, False)
            elif prev == "wall":
                db.set_cell_passable(self.conn, self.grid_id, x, y, True)
            _, mult, pas = db.load_grid(self.conn, self.grid_id)
            self.mult = mult
            self.passable = pas
            rows = db.export_cells_for_grid(self.conn, self.grid_id)
            assert self.meta
            codes = [["normal"] * self.meta.width for _ in range(self.meta.height)]
            for r in rows:
                codes[int(r["y"])][int(r["x"])] = str(r["terrain_code"])
            self.codes = codes
        self.grid_canvas.mult = self.mult
        self.grid_canvas.passable = self.passable
        self.grid_canvas.terrain_codes = self.codes
        self.grid_canvas.set_markers(self.start, self.goal)

    def clear_viz(self) -> None:
        if self._anim_after:
            self.master.after_cancel(self._anim_after)
            self._anim_after = None
        self._visited_order.clear()
        self._anim_idx = 0
        self.grid_canvas.clear_visual()

    def run_search(self) -> None:
        if not self.meta or self.start is None or self.goal is None:
            messagebox.showwarning("Поиск", "Задайте старт и цель (режимы «Старт» и «Цель»).")
            return
        self.clear_viz()
        sx, sy = self.start
        gx, gy = self.goal
        if (sx, sy) == (gx, gy):
            self._last_cost = 0.0
            self._last_path = [self.start]
            self.grid_canvas.set_visual({self.start}, [self.start])
            self.status.set("Старт и цель совпадают. Длина пути 0.")
            return

        visited_order: list[tuple[int, int]] = []
        cost, path, _snaps = pf.dijkstra_shortest_path(
            self.meta.width,
            self.meta.height,
            self.passable,
            self.mult,
            self.start,
            self.goal,
            visited_order=visited_order,
        )
        self._last_cost = cost
        self._last_path = path or []
        if cost is None or path is None:
            self.status.set("Путь не существует.")
            self.grid_canvas.set_visual(set(visited_order), [])
            messagebox.showinfo("Результат", "До цели нет проходимого пути.")
            return

        self._visited_order = visited_order
        self._anim_idx = 0
        step = max(1, self.anim_steps_per_tick.get())
        total = len(visited_order)
        if total > 500_000:
            self.grid_canvas.set_visual(set(visited_order), path)
            self.status.set(
                f"Готово. Стоимость ≈ {cost:.4f}, шагов {len(path)}. "
                f"Обойдено {total} клеток (анимация отключена из‑за размера)."
            )
            return

        def tick() -> None:
            n = min(self._anim_idx + step, len(self._visited_order))
            vis = set(self._visited_order[:n])
            show_path = path if n >= len(self._visited_order) else []
            self.grid_canvas.set_visual(vis, show_path)
            self._anim_idx = n
            self.status.set(
                f"Анимация: {n}/{len(self._visited_order)}  |  "
                f"Стоимость пути ≈ {cost:.4f}  |  длина {len(path)} клеток"
            )
            if n < len(self._visited_order):
                self._anim_after = self.master.after(1, tick)
            else:
                self._anim_after = None
                self.status.set(
                    f"Готово. Стоимость ≈ {cost:.4f}, клеток в пути {len(path)}, "
                    f"раскрыто вершин {len(self._visited_order)}."
                )

        tick()


def main() -> None:
    root = tk.Tk()
    try:
        from ctypes import windll  # type: ignore

        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    style = ttk.Style()
    if "vista" in style.theme_names():
        style.theme_use("vista")
    MainApp(root)
    root.geometry("1100x720")
    root.minsize(640, 480)
    root.mainloop()


if __name__ == "__main__":
    main()
