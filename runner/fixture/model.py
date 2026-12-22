import math

import bpy
from mathutils import Euler, Matrix, Vector

materials = {}
basis = Matrix.Rotation(math.pi / 2, 4, "X")
for shape, color, pos, size, rotation in PARTS:  # noqa: F821 - construction commands supplied by the fixture
    if shape == "box":
        bpy.ops.mesh.primitive_cube_add(size=1)
    else:
        bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=1, depth=1)
    obj = bpy.context.object
    if color not in materials:
        mat = bpy.data.materials.new(name="Finish-" + color)
        mat.diffuse_color = tuple((v / 255) ** 2.2 for v in bytes.fromhex(color)) + (1,)
        materials[color] = mat
    obj.data.materials.append(materials[color])

    transform = Matrix.LocRotScale(Vector(pos), Euler(rotation), Vector(size))
    if shape != "box":
        transform = transform @ Matrix.Rotation(math.pi / 2, 4, "X")
    obj.matrix_world = basis @ transform
bpy.context.view_layer.update()
