"""Generate an undirected indoor routing graph in the source CRS."""

import json
import sys
from collections import defaultdict
from heapq import heappop, heappush
from itertools import pairwise
from math import dist
from pathlib import Path

from osgeo import ogr

ogr.UseExceptions()
TOLERANCE = 0.001
DOOR_PENALTY = 20
STAIR_COST = 10


def geometry(feature):
    return ogr.CreateGeometryFromJson(json.dumps(feature["geometry"]))


def coordinates(point):
    # Collapse floating-point noise on otherwise coincident axes.
    return tuple(round(v, 6) for v in point.GetPoint_2D())


def corridor_axes(polygon):
    # Sweep both ways. Long strips vote for their centre line, so alcoves
    # and small wall offsets do not shift an entire corridor.
    axes = [set(), set()]
    for axis in (0, 1):
        rings = [[(round(p[1-axis], 6), round(p[axis], 6)) for p in ring.GetPoints()]
                 for ring in polygon]
        cuts = sorted({x for ring in rings for x, _ in ring})
        support = defaultdict(float)
        for start, end in pairwise(cuts):
            mid = (start + end) / 2
            hits = sorted(y + (mid-x) * (v-y) / (u-x)
                          for ring in rings for (x, y), (u, v) in pairwise(ring)
                          if min(x, u) < mid < max(x, u))
            for low, high in zip(hits[::2], hits[1::2]):
                if end - start >= high - low:
                    support[round((low + high) / 2, 6)] += end - start
        for value in sorted(support, key=support.get, reverse=True):
            if all(abs(value - other) > 5 for other in axes[axis]):
                axes[axis].add(value)
    return axes


def on_axis(center, guides, polygon):
    # Start on a trunk so the first branch cannot bypass the centre line.
    candidates = [(x, center[1]) for x in guides[0]] + [(center[0], y) for y in guides[1]]
    inner = polygon.Buffer(-0.4)
    point = ogr.Geometry(ogr.wkbPoint)
    for p in sorted(candidates, key=lambda p: dist(center, p)):
        point.SetPoint_2D(0, *p)
        if inner.Contains(point):
            return p
    return center


def grid(polygon, terminals, guides):
    # Sample the middle of each strip between consecutive wall coordinates.
    # Include terminal axes so doors can join the grid at right angles.
    axes = []
    for axis in (0, 1):
        walls = sorted({round(p[axis], 6) for ring in polygon for p in ring.GetPoints()})
        values = {round((a + b) / 2, 6) for a, b in pairwise(walls)}
        if any(guides):
            # Let end doors turn onto the trunk shortly after the threshold.
            values.update(round(wall + delta, 6) for wall in walls for delta in (-1, 1))
        axes.append(sorted(values | guides[axis] | {p[axis] for p in terminals}))

    outer = polygon.Buffer(TOLERANCE)
    bounds = outer.CreatePreparedGeometry()
    inner = polygon.Buffer(-0.4)
    interior = inner.CreatePreparedGeometry()
    inset = polygon.Buffer(-TOLERANCE)
    walkable = inset.CreatePreparedGeometry()
    graph = defaultdict(dict)
    above = {}
    point = ogr.Geometry(ogr.wkbPoint)
    line = ogr.Geometry(ogr.wkbLineString)
    for y in axes[1]:
        left = None
        for x in axes[0]:
            p = (x, y)
            point.SetPoint_2D(0, *p)
            if not bounds.Contains(point):
                continue
            for q in (left, above.get(x)):
                if q is None:
                    continue
                line.SetPoint_2D(0, *p)
                line.SetPoint_2D(1, *q)
                if bounds.Contains(line):
                    # Prefer the interior over following a wall or grazing a corner.
                    cost = dist(p, q) * (1 if interior.Contains(line) else 3)
                    axis = 0 if p[0] == q[0] else 1
                    if not walkable.Intersects(line):
                        cost *= 100
                    elif p[axis] in guides[axis] and interior.Contains(line):
                        cost *= 0.001
                    graph[p][q] = graph[q][p] = cost
            left = above[x] = p
    return graph


def room_connections(graph, terminals, join):
    # Grow a shortest-path tree from each terminal simultaneously. Keep the
    # cheapest crossing for each pair of neighbouring regions, preserving loops.
    queue = [(0, p, p) for p in sorted(terminals)]
    owner, parent, distance = {}, {}, {}
    crossings = {}
    while queue:
        cost, p, prev = heappop(queue)
        if p in owner:
            continue
        owner[p] = owner.get(prev, p)
        parent[p] = prev
        distance[p] = cost
        for q, weight in graph[p].items():
            if q not in owner:
                heappush(queue, (cost + weight, q, p))
            elif owner[q] != owner[p]:
                pair = tuple(sorted((owner[p], owner[q])))
                candidate = (cost + weight + distance[q], p, q)
                if pair not in crossings or candidate < crossings[pair]:
                    crossings[pair] = candidate

    links = defaultdict(set)

    def link(p, q):
        links[p].add(q)
        links[q].add(p)

    for _, a, b in sorted(crossings.values()):
        if not join(terminals[owner[a]], terminals[owner[b]]):
            continue
        link(a, b)
        for p in (a, b):
            while p != parent[p]:
                link(p, parent[p])
                p = parent[p]

    return simplify(links, terminals)


def rooted_connections(graph, terminals, center, *, landing):
    # Share a trunk across all doors instead of joining nearby doors along walls.
    queue = [(0, center, center)]
    parent = {}
    while queue:
        cost, p, prev = heappop(queue)
        if p in parent:
            continue
        parent[p] = prev
        # A landing may lead directly to a room, but its door must never
        # serve as an intermediate point on the way to a corridor exit.
        if landing and p != center and p in terminals:
            continue
        for q, weight in graph[p].items():
            if q not in parent:
                heappush(queue, (cost + weight, q, p))

    links = defaultdict(set)
    joined = {center}
    for p in terminals:
        while p in parent and p not in joined:
            joined.add(p)
            q = parent[p]
            links[p].add(q)
            links[q].add(p)
            p = q
    return simplify(links, terminals)


def simplify(links, terminals):
    # Remove intermediate samples on straight segments.
    for p in list(links):
        if p in terminals or len(links[p]) != 2:
            continue
        a, b = links[p]
        if a[0] == b[0] or a[1] == b[1]:
            links[a].remove(p)
            links[b].remove(p)
            del links[p]
            links[a].add(b)
            links[b].add(a)
    return links


def chamfer(links, terminals, polygon, corridor):
    """Replace elbows with diagonals and let corridor traffic turn either way."""
    bounds = polygon.Buffer(TOLERANCE)
    result = defaultdict(set)
    cuts = {}

    def link(a, b):
        result[a].add(b)
        result[b].add(a)

    for p, neighbours in links.items():
        if p in terminals or (len(neighbours) != 2 and not corridor):
            continue
        horizontal = sorted(q for q in neighbours if p[1] == q[1])
        vertical = sorted(neighbours - set(horizontal))
        if not horizontal or not vertical:
            continue

        # Reserve part of each straight run for the next turn or threshold.
        size = min(1.25, 0.45 * min(dist(p, q) for q in neighbours))
        while size > 1e-8:
            ends = {q: tuple(x + size if y > x else x - size if y < x else x
                             for x, y in zip(p, q)) for q in neighbours}
            diagonals = [(ends[a], ends[b]) for a in horizontal for b in vertical]
            line = ogr.Geometry(ogr.wkbLineString)
            for a, b in diagonals:
                line.SetPoint_2D(0, *a)
                line.SetPoint_2D(1, *b)
                if not bounds.Contains(line):
                    break
            else:
                for q, end in ends.items():
                    cuts[p, q] = end
                for a, b in diagonals:
                    link(a, b)
                # Retain straight-through travel at T and four-way junctions.
                for axis in (horizontal, vertical):
                    if len(axis) == 2:
                        for q in axis:
                            link(p, ends[q])
                break
            size /= 2

    for p, neighbours in links.items():
        for q in neighbours:
            if p < q:
                link(cuts.get((p, q), p), cuts.get((q, p), q))
    return simplify(result, terminals)


def build(directory):
    def read(name):
        return json.loads((directory / name).read_text())

    doors = read("doors.geojson")
    adjacent = defaultdict(list)
    preferred = set()
    for row in read("doors_connections.json"):
        key = row["object_type"], row["object_id"]
        adjacent[key].append(row["door_id"])
        if key[0] == "corridors":
            preferred.add(row["door_id"])

    points, paths = [], []
    positions, penalties, stairs = {}, {}, {}

    def add_point(p, floor, **props):
        index = len(points) + 1
        positions[index] = p
        points.append(dict(type="Feature", id=index, properties=dict(floor=floor, **props),
                           geometry=dict(type="Point", coordinates=p)))
        return index

    def add_path(a, b, floor, **props):
        coords = [positions[a], positions[b]]
        length = dist(*coords)
        cost = STAIR_COST if "to_floor" in props else length
        cost += (penalties.get(a, 0) + penalties.get(b, 0)) / 2
        props.update({"from": a, "to": b, "floor": floor, "cost": cost})
        paths.append(dict(type="Feature", id=len(paths) + 1, properties=props,
                          geometry=dict(type="LineString", coordinates=coords)))

    # Treat each corridor and landing as connected on its own floor.
    # A room may only join previously disconnected door groups.
    groups = {}

    def representative(node):
        while node in groups:
            node = groups[node]
        return node

    def join(a, b):
        a, b = representative(a), representative(b)
        if a == b:
            return False
        groups[b] = a
        return True

    room_ids = defaultdict(list)
    for (layer, fid), ids in adjacent.items():
        if layer == "rooms":
            for door in ids:
                room_ids[door].append(fid)


    door_nodes = {}
    for door in doors["features"]:
        fid = door["id"]
        line = geometry(door)
        p = coordinates(line.Value(line.Length() / 2))
        node = add_point(p, door["properties"]["floor"], door_id=fid,
                         corridor=fid in preferred, room_ids=room_ids[fid])
        door_nodes[fid] = node
        if fid not in preferred:
            penalties[node] = DOOR_PENALTY

    for layer in ("stairs", "corridors", "rooms"):
        features = read(layer + ".geojson")["features"]
        if layer == "rooms":
            # Give doors an approach from the corridor side before considering
            # routes through deeper rooms in the same suite.
            features.sort(key=lambda f: preferred.isdisjoint(adjacent[layer, f["id"]]))
        for feature in features:
            fid = feature["id"]
            floor = feature["properties"]["floor"]
            source = dict(object_type=layer, object_id=fid)
            nodes = {positions[door_nodes[d]]: door_nodes[d] for d in adjacent[layer, fid]}
            polygon = geometry(feature)
            guides = corridor_axes(polygon) if layer == "corridors" else (set(), set())
            if layer == "rooms":
                if len({representative(node) for node in nodes.values()}) < 2:
                    continue
            else:
                center = coordinates(polygon.PointOnSurface())
                if any(guides):
                    center = on_axis(center, guides, polygon)
                root = add_point(center, floor, **source)
                if layer == "stairs" and feature["properties"]["stair_id"] is not None:
                    stairs[feature["properties"]["stair_id"], floor] = root
                nodes[center] = root
                if len(nodes) == 1:
                    continue
            graph = grid(polygon, nodes, guides)
            if layer == "rooms":
                links = room_connections(graph, nodes, join)
            else:
                links = rooted_connections(graph, nodes, center, landing=layer == "stairs")
                seen = set()
                pending = [center]
                while pending:
                    p = pending.pop()
                    if p not in seen:
                        seen.add(p)
                        pending.extend(links[p])
                if not seen.issuperset(nodes):
                    raise ValueError(f"Disconnected terminals in {layer} {fid}: {nodes.keys() - seen}")
                for node in nodes.values():
                    join(root, node)
            links = chamfer(links, nodes, polygon, layer == "corridors")
            for p in sorted(links):
                if p not in nodes:
                    nodes[p] = add_point(p, floor)
            for p in sorted(links):
                for q in sorted(links[p]):
                    if p < q:
                        add_path(nodes[p], nodes[q], floor, **source)

    for (stair, floor), node in stairs.items():
        above = stairs.get((stair, floor + 1))
        if above:
            add_path(node, above, floor, to_floor=floor + 1, stair_id=stair)

    for name, features in (("waypoints", points), ("paths", paths)):
        collection = dict(type="FeatureCollection", name=name, crs=doors["crs"], features=features)
        (directory / (name + ".geojson")).write_text(json.dumps(collection) + "\n")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
