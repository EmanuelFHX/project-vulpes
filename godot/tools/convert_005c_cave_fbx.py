import bpy
from pathlib import Path
from mathutils import Vector

godot_dir = Path(__file__).resolve().parents[1]
source = godot_dir / "assets/external/natural_structures/originals/orbitstudios-lowpoly-cave-entrance/Cave_Entrance_lowpoly/Cave_Entrance.fbx"
target = godot_dir / "assets/external/natural_structures/imported/cave_entrance.glb"
target.parent.mkdir(parents=True, exist_ok=True)

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
bpy.ops.import_scene.fbx(filepath=str(source), automatic_bone_orientation=False, use_custom_normals=True)
meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
if not meshes:
    raise RuntimeError("FBX did not contain mesh objects")
for obj in meshes:
    obj.name = "CaveEntrance_" + obj.name.replace(" ", "_")
    obj.data.name = obj.name + "_Mesh"
    obj.data.validate(verbose=True, clean_customdata=False)
    obj.data.update()
    if len(obj.data.polygons) == 0:
        raise RuntimeError("Imported mesh has no faces: " + obj.name)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.shade_flat()
    points = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    mins = [min(point[axis] for point in points) for axis in range(3)]
    maxs = [max(point[axis] for point in points) for axis in range(3)]
    print("RAP-WORLD-005C CAVE BOUNDS | %s | min=%s max=%s" % (obj.name, mins, maxs))
bpy.ops.export_scene.gltf(
    filepath=str(target),
    export_format="GLB",
    use_selection=False,
    export_apply=True,
    export_yup=True,
    export_texcoords=True,
    export_normals=True,
    export_materials="EXPORT",
)
print("RAP-WORLD-005C CAVE CONVERT | meshes=%d faces=%d path=%s" % (len(meshes), sum(len(obj.data.polygons) for obj in meshes), target))
