"""Run in a new Blender process on an already saved file, with autoexec disabled."""

import bpy
import json
import math
import struct
from pathlib import Path

scene = bpy.context.scene
objects = list(scene.objects)
meshes = [o for o in objects if o.type == "MESH" and len(o.data.polygons)]
if not meshes or any(o.type not in {"MESH", "EMPTY"} for o in objects):
    raise RuntimeError("Expected vehicle meshes and grouping empties")
if bpy.data.libraries:
    raise RuntimeError("External libraries are not allowed")
for image in bpy.data.images:
    if image.source in {"FILE", "TILED", "MOVIE", "SEQUENCE"} and not image.packed_file:
        raise RuntimeError("Missing or unpacked texture")
if any(
    not o.data.materials or any(m is None for m in o.data.materials) for o in meshes
):
    raise RuntimeError("Missing materials")
mats = {m.name for o in meshes for m in o.data.materials}
coords = [
    (v.x, v.z, -v.y)
    for o in meshes
    for vertex in o.data.vertices
    for v in [o.matrix_world @ vertex.co]
]
bounds = [op(axis) for op in (min, max) for axis in zip(*coords)]
if not all(math.isfinite(v) for v in bounds):
    raise RuntimeError("Bad transforms")
options = {
    "export_format": "GLB",
    "export_yup": True,
    "export_materials": "EXPORT",
    "export_animations": False,
    "export_apply": True,
}
result = bpy.ops.export_scene.gltf(filepath="/work/rickshaw.glb", **options)
if "FINISHED" not in result:
    raise RuntimeError("Export failed")
with Path("rickshaw.glb").open("rb") as stream:
    magic, version, size, length, kind = struct.unpack("<4sIII4s", stream.read(20))
    if (
        magic != b"glTF"
        or version != 2
        or kind != b"JSON"
        or size != Path("rickshaw.glb").stat().st_size
    ):
        raise RuntimeError("Incomplete GLB")
    gltf = json.loads(stream.read(length))
    if any(
        "uri" in entry for key in ("buffers", "images") for entry in gltf.get(key, [])
    ):
        raise RuntimeError("External GLB dependency")
Path("model.json").write_text(
    json.dumps(
        {
            "blender": True,
            "bounds": bounds,
            "meshes": len(meshes),
            "materials": len(mats),
            "vertices": len(coords),
            "export": options,
            "version": bpy.app.version_string,
            "objects": [
                {"vertices": len(o.data.vertices), "polygons": len(o.data.polygons)}
                for o in meshes
            ],
        }
    )
)
