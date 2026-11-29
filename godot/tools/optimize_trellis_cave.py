"""Create a separate, UV-preserving decimated copy of the supplied cave GLB."""

from __future__ import annotations

import bpy
from pathlib import Path


SOURCE = Path(__file__).parents[1] / "assets/external/natural_structures/caves/cave_entrance_trellis.glb"
OUTPUT = SOURCE.with_name("cave_entrance_trellis_optimized.glb")
TARGET_TRIANGLES = 40_000


def main() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.ops.import_scene.gltf(filepath=str(SOURCE))

    mesh_objects = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    if len(mesh_objects) != 1:
        raise RuntimeError(f"Expected one mesh object, found {len(mesh_objects)}")
    obj = mesh_objects[0]
    obj.data.calc_loop_triangles()
    source_triangles = len(obj.data.loop_triangles)
    if source_triangles <= TARGET_TRIANGLES:
        raise RuntimeError(f"Source has only {source_triangles} triangles")

    ratio = TARGET_TRIANGLES / source_triangles
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    modifier = obj.modifiers.new(name="RAP-WORLD-005D_40k", type="DECIMATE")
    modifier.decimate_type = "COLLAPSE"
    modifier.ratio = ratio
    modifier.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    obj.data.calc_loop_triangles()
    optimized_triangles = len(obj.data.loop_triangles)

    uv_layers = len(obj.data.uv_layers)
    material_count = len(obj.data.materials)
    if not 25_000 <= optimized_triangles <= 50_000:
        raise RuntimeError(f"Decimator produced {optimized_triangles} triangles, outside target range")
    if uv_layers == 0 or material_count == 0:
        raise RuntimeError(f"UV/material preservation failed: UV layers={uv_layers}, materials={material_count}")

    bpy.ops.export_scene.gltf(
        filepath=str(OUTPUT),
        export_format="GLB",
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_keep_originals=False,
    )
    print(
        f"TRELLIS CAVE OPTIMIZED | input={source_triangles} triangles | "
        f"output={optimized_triangles} triangles | ratio={ratio:.6f} | "
        f"uv_layers={uv_layers} | materials={material_count} | file={OUTPUT}"
    )


if __name__ == "__main__":
    main()
