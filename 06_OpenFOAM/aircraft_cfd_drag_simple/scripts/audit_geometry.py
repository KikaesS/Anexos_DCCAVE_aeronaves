"""Report the dimensions and orientation of the binary STL used by OpenFOAM."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct


def audit(stl):
    raw = stl.read_bytes()
    count, = struct.unpack_from("<I", raw, 80)
    if len(raw) != 84 + 50 * count:
        raise ValueError("Unexpected binary STL length")

    minimum, maximum = [math.inf] * 3, [-math.inf] * 3
    areas, volumes = [], []
    for record in struct.iter_unpack("<12fH", memoryview(raw)[84:]):
        a, b, c = record[3:6], record[6:9], record[9:12]
        for i, coordinates in enumerate(zip(a, b, c)):
            minimum[i] = min(minimum[i], *coordinates)
            maximum[i] = max(maximum[i], *coordinates)
        u = [bi - ai for ai, bi in zip(a, b)]
        v = [ci - ai for ai, ci in zip(a, c)]
        cross = [u[1]*v[2] - u[2]*v[1], u[2]*v[0] - u[0]*v[2], u[0]*v[1] - u[1]*v[0]]
        areas.append(0.5 * math.sqrt(sum(x*x for x in cross)))
        volumes.append(sum(x*y for x, y in zip(a, cross)) / 6)

    return dict(sha256=hashlib.sha256(raw).hexdigest(), triangles=count,
                bounds_m=[minimum, maximum], wetted_area_m2=math.fsum(areas),
                signed_enclosed_volume_m3=math.fsum(volumes),
                zero_area_triangles=sum(a == 0 for a in areas))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stl", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(audit(args.stl), indent=2) + "\n", encoding="utf-8")
