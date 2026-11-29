import bpy
from pathlib import Path

godot_dir = Path(__file__).resolve().parents[1]
source = godot_dir / "assets/external/natural_structures/originals/agdg-reject-low-poly-cave-assets/cave_stone.obj"
target = godot_dir / "assets/external/natural_structures/imported/cave_stone.glb"
target.parent.mkdir(parents=True, exist_ok=True)

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
bpy.ops.wm.obj_import(filepath=str(source), forward_axis="NEGATIVE_Z", up_axis="Y")
meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
if not meshes:
    raise RuntimeError("OpenGameArt cave_stone.obj did not contain a mesh")

stone = bpy.data.materials.new("CaveStone_CC0_Neutral")
stone.diffuse_color = (0.43, 0.43, 0.42, 1.0)
stone.use_nodes = True
principled = stone.node_tree.nodes.get("Principled BSDF")
if principled is None:
    principled = stone.node_tree.nodes.new("ShaderNodeBsdfPrincipled")
output = stone.node_tree.nodes.get("Material Output")
if output is None:
    output = stone.node_tree.nodes.new("ShaderNodeOutputMaterial")
stone.node_tree.links.new(principled.outputs["BSDF"], output.inputs["Surface"])
principled.inputs["Base Color"].default_value = stone.diffuse_color
principled.inputs["Roughness"].default_value = 0.92

for obj in meshes:
    obj.name = "OpenGameArtCaveStone"
    obj.data.validate(verbose=True, clean_customdata=False)
    obj.data.update()
    if not obj.data.polygons:
        raise RuntimeError("Cave stone mesh has no faces")
    obj.data.materials.clear()
    obj.data.materials.append(stone)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.shade_flat()
    dimensions = tuple(round(float(value), 4) for value in obj.dimensions)
    print("RAP-WORLD-005C CAVE STONE | %s | vertices=%d faces=%d dimensions=%s" % (obj.name, len(obj.data.vertices), len(obj.data.polygons), dimensions))

bpy.ops.export_scene.gltf(
    filepath=str(target),
    export_format="GLB",
    use_selection=False,
    export_apply=True,
    export_texcoords=True,
    export_normals=True,
    export_materials="EXPORT",
)
print("RAP-WORLD-005C CAVE STONE CONVERTED | %s" % target)
