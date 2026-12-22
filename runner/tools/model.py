"""Background Blender entry point for the modeling tool."""

import bpy
import json
import runpy
from pathlib import Path

bpy.ops.wm.read_factory_settings(use_empty=True)
events = []


def record(scene, graph):
    for update in graph.updates:
        if isinstance(update.id, bpy.types.Object) and update.id.type == "MESH":
            if update.is_updated_geometry or update.is_updated_transform:
                events.append(
                    {
                        "geometry": bool(update.is_updated_geometry),
                        "transform": bool(update.is_updated_transform),
                    }
                )


bpy.app.handlers.depsgraph_update_post.append(record)
runpy.run_path("/work/model.py", run_name="__main__")
bpy.context.view_layer.update()
if not events:
    raise RuntimeError("No mesh operations")
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath="/work/rickshaw.blend", compress=True)
Path("operations.json").write_text(json.dumps({"updates": events}))
