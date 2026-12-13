"""Check the generated graph against exported polygons and door connections."""

import json
from collections import defaultdict
from math import atan2, degrees, dist
from pathlib import Path

from navigation import STAIR_COST, TOLERANCE, geometry


def features(layer):
    data = json.loads(Path(f"build/{layer}.geojson").read_text())
    assert data["crs"]["properties"]["name"].endswith("3857")
    return {f["id"]: f for f in data["features"]}


points = features("waypoints")
doors = features("doors")
connections = json.loads(Path("build/doors_connections.json").read_text())
preferred = {r["door_id"] for r in connections if r["object_type"] == "corridors"}
areas = {(layer, fid): f for layer in ("rooms", "corridors", "stairs")
         for fid, f in features(layer).items()}
bounds = {key: geometry(f).Buffer(TOLERANCE) for key, f in areas.items()}
door_nodes = {}
roots = {}
for node, point in points.items():
    props = point["properties"]
    if "door_id" in props:
        door = props["door_id"]
        door_nodes[door] = node
        assert props["corridor"] == (door in preferred)
        line = geometry(doors[door])
        assert line.Value(line.Length() / 2).Distance(geometry(point)) < TOLERANCE
    elif "object_type" in props:
        roots[props["object_type"], props["object_id"]] = node
assert door_nodes.keys() == doors.keys()
assert roots.keys() == {key for key in areas if key[0] != "rooms"}
area_nodes = defaultdict(set)
room_ids = defaultdict(set)
for row in connections:
    key = row["object_type"], row["object_id"]
    area_nodes[key].add(door_nodes[row["door_id"]])
    if key[0] == "rooms":
        room_ids[row["door_id"]].add(key[1])
for door, node in door_nodes.items():
    assert set(points[node]["properties"]["room_ids"]) == room_ids[door]

horizontal = defaultdict(set)

graphs = defaultdict(lambda: defaultdict(set))
for edge in features("paths").values():
    props = edge["properties"]
    a, b = props["from"], props["to"]
    u, v = points[a], points[b]
    x, y = edge["geometry"]["coordinates"]
    assert [x, y] == [p["geometry"]["coordinates"] for p in (u, v)]
    assert u["properties"]["floor"] == props["floor"]
    if "to_floor" in props:
        assert v["properties"]["floor"] == props["to_floor"] == props["floor"] + 1
        for p in (u, v):
            stair = areas["stairs", p["properties"]["object_id"]]
            assert stair["properties"]["stair_id"] == props["stair_id"]
        assert props["cost"] == STAIR_COST
        continue
    key = props["object_type"], props["object_id"]
    assert v["properties"]["floor"] == props["floor"] == areas[key]["properties"]["floor"]
    dx, dy = (abs(a - b) for a, b in zip(x, y))
    assert x != y and (not dx or not dy or abs(dx - dy) < 1e-9)
    assert bounds[key].Contains(geometry(edge)), edge
    for point in (u, v):
        door = point["properties"].get("door_id")
        if door is not None:
            line = geometry(doors[door])
            start, end = line.GetPoint_2D(0), line.GetPoint_2D(line.GetPointCount() - 1)
            # Axis-aligned doors should be approached perpendicular to the wall.
            for axis in (0, 1):
                if abs(start[axis] - end[axis]) < TOLERANCE:
                    assert x[axis] != y[axis] and x[1-axis] == y[1-axis], door
    penalized = any(p["properties"].get("corridor") is False for p in (u, v))
    assert (props["cost"] > dist(x, y)) == penalized
    horizontal[a].add(b)
    horizontal[b].add(a)
    graphs[key][a].add(b)
    graphs[key][b].add(a)


# At ordinary bends, the travel direction changes by exactly 45 degrees.
for node, neighbours in horizontal.items():
    if len(neighbours) != 2 or "object_type" in points[node]["properties"]:
        continue
    x, y = points[node]["geometry"]["coordinates"]
    angles = []
    for other in neighbours:
        a, b = points[other]["geometry"]["coordinates"]
        angles.append(degrees(atan2(b - y, a - x)))
    turn = abs(abs(angles[0] - angles[1]) - 180)
    assert round(turn, 3) in (0, 45), (node, turn)


def reachable(graph, root):
    seen = set()
    pending = [root]
    while pending:
        node = pending.pop()
        if node not in seen:
            seen.add(node)
            pending.extend(graph[node])
    return seen


for key, root in roots.items():
    assert area_nodes[key] <= reachable(graphs[key], root), key
    if key[0] == "stairs":
        # Each exit must be reachable from the landing without passing
        # another door, including doors of directly adjoining rooms.
        for node in area_nodes[key]:
            assert len(graphs[key][node]) == 1, (key, node)
            door = points[node]["properties"]["door_id"]
            if door not in preferred and room_ids[door]:
                assert len(horizontal[node]) == 1, (key, door)

# Every formerly connected pair of doors must remain reachable on that
# floor, even when their direct shortcut through a classroom is gone.
for key, nodes in area_nodes.items():
    if key[0] == "rooms":
        assert nodes <= reachable(horizontal, next(iter(nodes))), key
        if len(nodes) <= 1:
            assert not graphs[key]
        for node, neighbours in graphs[key].items():
            assert len(neighbours) > 1 or node in nodes

# No room segment should be replaceable by another same-floor route.
for key, graph in graphs.items():
    if key[0] != "rooms":
        continue
    for a, neighbours in graph.items():
        for b in neighbours:
            if a < b:
                horizontal[a].remove(b)
                horizontal[b].remove(a)
                assert b not in reachable(horizontal, a), (key, a, b)
                horizontal[a].add(b)
                horizontal[b].add(a)
