"""Кратчайший путь на сетке: ортогональ (1), диагональ (√2), «конь» (√5).

Классический алгоритм Ли — для равных весов рёбер; здесь веса различаются
(длина шага × тип поверхности), поэтому используется волна Дейкстры
(приоритетная очередь), дающая кратчайший путь.

Стоимость ребра = евклидова длина шага × множитель целевой клетки (тип поверхности).
Диагональ: запрет «перерезания угла» — обе ортогональные соседние к цели клетки должны быть проходимы.
Ход конём: допустим, если существует L-образный путь без препятствий (один из двух стандартных порядков).
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass
from typing import Callable, Iterable, Optional

Coord = tuple[int, int]
EdgeStep = tuple[Coord, float]  # (neighbor, geometric_length)


def _knight_path_cells(x: int, y: int, nx: int, ny: int) -> list[list[Coord]]:
    """Две альтернативы порядка хода коня; для каждой — все клетки, которые должны быть проходимы (включая цель)."""
    dx, dy = nx - x, ny - y
    if abs(dx) + abs(dy) != 3 or abs(dx) * abs(dy) != 2:
        return []
    sx = 1 if dx > 0 else -1
    sy = 1 if dy > 0 else -1
    paths: list[list[Coord]] = []
    if abs(dx) == 2:
        paths.append([(x + sx, y), (x + 2 * sx, y), (nx, ny)])
        paths.append([(x, y + sy), (x + sx, y + sy), (nx, ny)])
    else:
        paths.append([(x, y + sy), (x, y + 2 * sy), (nx, ny)])
        paths.append([(x + sx, y), (x + sx, y + sy), (nx, ny)])
    return paths


def iter_neighbors(
    x: int,
    y: int,
    width: int,
    height: int,
    passable: list[list[bool]],
) -> Iterable[EdgeStep]:
    """Генерация допустимых рёбер из (x,y). Источник уже предполагается проходимым."""

    def ok(px: int, py: int) -> bool:
        return 0 <= px < width and 0 <= py < height and passable[py][px]

    # Ортогональ
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        nx, ny = x + dx, y + dy
        if ok(nx, ny):
            yield (nx, ny), 1.0

    # Диагональ (√2), без срезания угла
    for dx, dy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        nx, ny = x + dx, y + dy
        if not ok(nx, ny):
            continue
        if not ok(x + dx, y) or not ok(x, y + dy):
            continue
        yield (nx, ny), math.sqrt(2.0)

    # Конь (√5)
    for dx, dy in (
        (2, 1),
        (2, -1),
        (-2, 1),
        (-2, -1),
        (1, 2),
        (1, -2),
        (-1, 2),
        (-1, -2),
    ):
        nx, ny = x + dx, y + dy
        if not ok(nx, ny):
            continue
        variants = _knight_path_cells(x, y, nx, ny)
        if not any(all(ok(px, py) for px, py in path) for path in variants):
            continue
        yield (nx, ny), math.sqrt(5.0)


@dataclass
class SearchSnapshot:
    """Снимок для визуализации волны / закрытого множества."""

    settled: Coord
    distance: float
    frontier_size: int


def dijkstra_shortest_path(
    width: int,
    height: int,
    passable: list[list[bool]],
    mult: list[list[float]],
    start: Coord,
    goal: Coord,
    on_relax: Optional[Callable[[Coord, float, Coord], None]] = None,
    snapshot_every: int = 0,
    visited_order: Optional[list[Coord]] = None,
) -> tuple[Optional[float], Optional[list[Coord]], list[SearchSnapshot]]:
    """
    Возвращает (длина_пути_или_None, путь_или_None, снимки).
    snapshot_every: если >0, записывать снимок каждые N извлечений из кучи.
    visited_order: если задан, дополняется координатами в порядке извлечения из очереди (волна Дейкстры).
    """
    sx, sy = start
    gx, gy = goal
    if not (0 <= sx < width and 0 <= sy < height and 0 <= gx < width and 0 <= gy < height):
        return None, None, []
    if not passable[sy][sx] or not passable[gy][gx]:
        return None, None, []
    if start == goal:
        return 0.0, [start], []

    dist: dict[Coord, float] = {start: 0.0}
    prev: dict[Coord, Coord] = {}
    heap: list[tuple[float, Coord]] = [(0.0, start)]
    visited: set[Coord] = set()
    snapshots: list[SearchSnapshot] = []
    pops = 0

    while heap:
        d, (x, y) = heapq.heappop(heap)
        if (x, y) in visited:
            continue
        if d > dist.get((x, y), math.inf):
            continue
        visited.add((x, y))
        if visited_order is not None and len(visited_order) < 2_000_000:
            visited_order.append((x, y))
        pops += 1
        if snapshot_every > 0 and pops % snapshot_every == 0:
            snapshots.append(
                SearchSnapshot(settled=(x, y), distance=d, frontier_size=len(heap))
            )

        if (x, y) == goal:
            path = _reconstruct(prev, start, goal)
            return d, path, snapshots

        for (nx, ny), geom in iter_neighbors(x, y, width, height, passable):
            w = geom * mult[ny][nx]
            nd = d + w
            key = (nx, ny)
            if nd < dist.get(key, math.inf):
                dist[key] = nd
                prev[key] = (x, y)
                heapq.heappush(heap, (nd, key))
                if on_relax is not None:
                    on_relax((x, y), nd, key)

    return None, None, snapshots


def _reconstruct(prev: dict[Coord, Coord], start: Coord, goal: Coord) -> list[Coord]:
    out: list[Coord] = [goal]
    cur = goal
    while cur != start:
        cur = prev[cur]
        out.append(cur)
    out.reverse()
    return out
