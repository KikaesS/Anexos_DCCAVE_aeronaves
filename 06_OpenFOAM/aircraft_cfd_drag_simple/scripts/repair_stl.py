"""Inspect an ASCII STL and remove coincident opposing facets at the wing tips."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--tip-slivers", action="store_true")
args = parser.parse_args()
raw = args.source.read_bytes()
records = re.findall(rb"(?m)^\s*facet normal[^\n]+\n.*?endfacet", raw, re.S)
if not records:
    parser.error("expected an ASCII STL")
count = len(records)
faces = [
    tuple(tuple(round(float(s), 6) for s in point.split())
          for point in re.findall(rb"(?m)^\s*vertex\s+([^\n]+)", record))
    for record in records
]
edges = defaultdict(list)
for i, face in enumerate(faces):
    for a, b in zip(face, face[1:] + face[:1]):
        edges[tuple(sorted((a, b)))].append(i)

links = defaultdict(list)
for uses in edges.values():
    if len(uses) == 2:
        a, b = uses
        links[a].append(b)
        links[b].append(a)

remaining = set(range(count))
components = []
drop = set()
while remaining:
    seed = min(remaining)
    stack, indices = [seed], []
    remaining.remove(seed)
    while stack:
        i = stack.pop()
        indices.append(i)
        for j in links[i]:
            if j in remaining:
                remaining.remove(j)
                stack.append(j)
    points = list(zip(*(p for i in indices for p in faces[i])))
    lo, hi = [min(axis) for axis in points], [max(axis) for axis in points]
    sliver = len(indices) in (2, 4) and max(b-a for a, b in zip(lo, hi)) < 0.005 and abs(lo[1]) > 34
    if args.tip_slivers and sliver:
        drop.update(indices)
    components.append({"triangles": len(indices), "min": lo, "max": hi, "removed": args.tip_slivers and sliver})

payload = b"solid aircraft\n" + b"\n".join(
    rec for i, rec in enumerate(records) if i not in drop) + b"\nendsolid aircraft\n"
counts = Counter(sum(i not in drop for i in uses) for uses in edges.values())
result = {"source": args.source.name, "source_sha256": hashlib.sha256(raw).hexdigest(),
          "sha256": hashlib.sha256(payload).hexdigest(), "triangles": count-len(drop),
          "edge_incidence": dict(counts), "components_before_removal": components}
print(json.dumps(result, indent=2))
if counts[1] or any(k > 2 for k in counts):
    raise SystemExit("Surface still has open or non-manifold edges")
with args.output.open("xb") as stream:
    stream.write(payload)
args.output.with_suffix(".json").write_text(json.dumps(result, indent=2)+"\n")


