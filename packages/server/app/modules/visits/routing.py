"""Match visits along AMap routes or the independent Wuhan demonstration network."""

import json
from collections import defaultdict
from functools import cache
from heapq import heappop, heappush
from itertools import pairwise
from math import cos, hypot, inf, radians
from pathlib import Path

from app.core import fail, get_place
from app.modules import maps

Point = tuple[float, float]
# Local plane at 30.58 degrees north. Distances are approximate metres.
NORTH = 111195
EAST = 95730


def length(a: Point, b: Point):
    east = NORTH * cos(radians((a[0] + b[0]) / 2))
    return hypot((a[0] - b[0]) * NORTH, (a[1] - b[1]) * east)


def project(p: Point, a: Point, b: Point):
    y, x = b[0] - a[0], b[1] - a[1]
    east = NORTH * cos(radians((a[0] + b[0]) / 2))
    scale = (y * NORTH) ** 2 + (x * east) ** 2
    if not scale:
        return a
    dot = (p[0] - a[0]) * y * NORTH**2 + (p[1] - a[1]) * x * east**2
    t = max(0, min(1, dot / scale))
    return a[0] + t * y, a[1] + t * x


def offset(path: list[Point], point: Point):
    """Minimum distance to the polyline and distance travelled to its nearest point."""
    best = inf
    progress = travelled = 0
    for a, b in pairwise(path):
        closest = project(point, a, b)
        distance = length(closest, point)
        if distance < best:
            best = distance
            progress = travelled + length(a, closest)
        travelled += length(a, b)
    return best, progress


def split_roads(lines):
    """Reconstruct junctions lost during simplification. The demo has no level data."""
    cells = defaultdict(set)
    cuts = {}
    for line in lines:
        for a, b in pairwise(map(tuple, line)):
            if a == b:
                continue
            edge = tuple(sorted((a, b)))
            if edge in cuts:
                continue
            cuts[edge] = {a, b}
            nearby = set()
            # Index short segments in ~200 m cells to avoid an all-pairs scan.
            for i in range(int(min(a[0], b[0]) * 500), int(max(a[0], b[0]) * 500) + 1):
                for j in range(
                    int(min(a[1], b[1]) * 500), int(max(a[1], b[1]) * 500) + 1
                ):
                    nearby.update(cells[i, j])
                    cells[i, j].add(edge)
            x, y = b[0] - a[0], b[1] - a[1]
            for c, d in nearby:
                if a in (c, d) or b in (c, d):
                    continue
                u, v = d[0] - c[0], d[1] - c[1]
                det = x * v - y * u
                if abs(det) < 1e-14:
                    continue
                dx, dy = c[0] - a[0], c[1] - a[1]
                t, w = (dx * v - dy * u) / det, (dx * y - dy * x) / det
                if 0 <= t <= 1 and 0 <= w <= 1:
                    p = (round(a[0] + t * x, 8), round(a[1] + t * y, 8))
                    cuts[edge].add(p)
                    cuts[c, d].add(p)
    for points in cuts.values():
        yield from pairwise(sorted(points))


@cache
def roads():
    root = Path(__file__).resolve().parents[3]
    source = root / "wuhan.json"
    if not source.exists():
        source = root.parent / "web/src/assets/wuhan.json"
    if not source.is_file():
        fail(503, "武汉示例路网暂不可用")
    data = json.loads(source.read_text(encoding="utf-8"))
    graph = defaultdict(dict)
    for a, b in split_roads(data["main"] + data["minor"]):
        graph[a][b] = graph[b][a] = length(a, b)
    # Ignore disconnected fragments left by simplification.
    remaining = set(graph)
    largest = set()
    while remaining:
        component = set()
        stack = [remaining.pop()]
        while stack:
            node = stack.pop()
            component.add(node)
            for neighbor in graph[node]:
                if neighbor in remaining:
                    remaining.remove(neighbor)
                    stack.append(neighbor)
        if len(component) > len(largest):
            largest = component
    edges = [(a, b) for a in graph if a in largest for b in graph[a] if a < b]
    return dict(graph), edges


def snap(point: Point, edges):
    distance, nearest, edge = min(
        (length(point, foot), foot, (a, b))
        for a, b in edges
        for foot in [project(point, a, b)]
    )
    if distance > 800:
        fail(422, "起点或终点超出武汉示例路网，请换一个附近地点")
    return nearest, edge


def shortest(graph, start, end, first, last):
    if first == last:
        return [start, end]
    # Seed both ends of the first edge and account for the final partial edge.
    costs = {node: length(start, node) for node in first}
    previous = {}
    queue = []
    for node, cost in costs.items():
        heappush(queue, (cost, node))
    while queue:
        cost, node = heappop(queue)
        if cost > costs[node]:
            continue
        if all(costs.get(target, inf) <= cost for target in last):
            break
        for neighbor, weight in graph[node].items():
            candidate = cost + weight
            if candidate < costs.get(neighbor, inf):
                costs[neighbor] = candidate
                previous[neighbor] = node
                heappush(queue, (candidate, neighbor))
    node = min(last, key=lambda n: costs[n] + length(n, end))
    path = [end, node]
    while node in previous:
        node = previous[node]
        path.append(node)
    return [start, *reversed(path)]


def plan(db, data):
    def point(key, coords):
        if coords:
            return coords.lat, coords.lon
        site = get_place(db, key)
        if site.kind != "place" or site.lat is None or site.lon is None:
            fail(422, "请选择有坐标的具体地点")
        return site.lat, site.lon

    start, end = (
        point(data.start_id, data.start_point),
        point(data.end_id, data.end_point),
    )
    if length(start, end) < 10:
        fail(422, "起点与终点太近，请重新选择")
    if data.mode != "demo" and (data.mode or maps.online()):
        return maps.directions(start, end, data.mode or "walking")
    graph, edges = roads()
    a, first = snap(start, edges)
    b, last = snap(end, edges)
    path = [start]
    for p in [*shortest(graph, a, b, first, last), end]:
        if p != path[-1]:
            path.append(p)
    return {
        "source": "demo",
        "path": path,
        "length_m": round(sum(length(a, b) for a, b in pairwise(path))),
    }
