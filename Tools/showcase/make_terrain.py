"""Write the Showcase's terrain as a glTF mesh: NavReadyPCG/ArtSource/generated/forest_terrain/ (media only; no engine).

    python -I Tools/showcase/make_terrain.py

A height field of 601 x 601 points over 300 m x 300 m from layout.height: flat where the cells stand, hills on both sides.
glTF is in metres with Y up; Unreal's importer turns (x, y, z) into (x, z, y) x 100.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import layout  # noqa: E402  (next to this script)

OUT = os.path.normpath(os.path.join(HERE, "..", "..", "NavReadyPCG", "ArtSource", "generated", "forest_terrain"))
N = 601


def main():
    axis = np.linspace(-layout.HALF, layout.HALF, N)
    z = np.array([[layout.height(x, y) for y in axis] for x in axis])
    gx, gy = np.gradient(z, axis, axis)
    normal = np.stack([-gx, -gy, np.ones_like(z)], axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    x, y = np.meshgrid(axis, axis, indexing="ij")
    pos = np.stack([x, z, y], axis=-1).reshape(-1, 3).astype(np.float32) / 100.0
    nor = np.stack([normal[..., 0], normal[..., 2], normal[..., 1]], axis=-1).reshape(-1, 3).astype(np.float32)
    uv = np.stack([x, y], axis=-1).reshape(-1, 2).astype(np.float32) / 300.0
    i = np.arange(N * N).reshape(N, N)
    a, b, c, d = i[:-1, :-1].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel(), i[:-1, 1:].ravel()
    # In glTF's right-handed Y-up space, counter-clockwise seen from above.
    idx = np.concatenate([np.stack([a, c, b], 1), np.stack([a, d, c], 1)]).astype(np.uint32)
    os.makedirs(OUT, exist_ok=True)
    blobs = [pos.tobytes(), nor.tobytes(), uv.tobytes(), idx.tobytes()]
    views, offset = [], 0
    for blob in blobs:
        views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(blob)})
        offset += len(blob)
    with open(os.path.join(OUT, "forest_terrain.bin"), "wb") as f:
        f.write(b"".join(blobs))
    json.dump({"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": "forest_terrain"}],
               "meshes": [{"name": "forest_terrain", "primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2}, "indices": 3, "material": 0}]}],
               "materials": [{"name": "forest_terrain"}],
               "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(pos), "type": "VEC3", "min": pos.min(0).tolist(), "max": pos.max(0).tolist()},
                             {"bufferView": 1, "componentType": 5126, "count": len(nor), "type": "VEC3"},
                             {"bufferView": 2, "componentType": 5126, "count": len(uv), "type": "VEC2"},
                             {"bufferView": 3, "componentType": 5125, "count": int(idx.size), "type": "SCALAR"}],
               "bufferViews": views, "buffers": [{"uri": "forest_terrain.bin", "byteLength": offset}]},
              open(os.path.join(OUT, "forest_terrain.gltf"), "w", encoding="utf-8"))
    print(f"OK: {len(pos)} points, {len(idx)} triangles, height {z.min():.0f} to {z.max():.0f} cm -> {OUT}")


if __name__ == "__main__":
    main()
