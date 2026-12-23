"""Build the Showcase map /Game/Showcase/Maps/Showcase: "The Morning Trail", a misty conifer forest at sunrise. A trail
runs through it between 12 cells. The map itself holds the terrain, the forest around the cells, the light and the mist;
what stands inside the cells is spawned at runtime by PCG, from ANRShowcaseDirector, which runs the project's own code
(cell actor, PCG graph, NavReady) on this trail. Media only: the benchmark map
(/Engine/Maps/Templates/Template_Default) is never opened or changed here.

Runs inside the editor (UE 5.8.4 Python) through the queue, after ue_import_assets.py and copy_mannequins.py:
    Tools/showcase/ue_python.bat Tools/showcase/ue_build_scene.py
The map and every material are rebuilt from scratch on each run, so the scene is reproducible from this file and layout.py.
Material and placement helpers copied from UE5-SquadQuery's Showcase pipeline and adapted.

Units are centimetres. The trail runs along X; the sun stands low ahead of a walker (+X), a little to the left.
"""
import glob
import json
import math
import os
import random
import sys

import unreal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import layout  # noqa: E402  (next to this script)

ART = "/Game/Showcase/Art"
MAT = "/Game/Showcase/Materials"
MAP = "/Game/Showcase/Maps/Showcase"
MANNY = "/Game/Characters/Mannequins"
MEL = unreal.MaterialEditingLibrary
assets = unreal.EditorAssetLibrary
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
PROJECT = os.path.normpath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
COUNTS = {}


def log(msg):
    unreal.log("SHOWCASE_SCENE " + msg)


def tex(path):
    texture = unreal.load_asset(f"{ART}/{path}")
    if not texture:
        raise RuntimeError(f"no texture {path}")
    return texture


def node_names(asset_id):
    """{imported mesh name: the model's own name for it}: the assets are called after the file's mesh data (Plane_037), the
    readable names (grass_medium_01_small_a_LOD0) belong to the nodes."""
    out = {}
    for path in glob.glob(os.path.join(PROJECT, "ArtSource", "polyhaven", asset_id, "*k.gltf")):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        out = {data["meshes"][n["mesh"]]["name"].replace(".", "_").replace(" ", "_"): n["name"] for n in data["nodes"] if "mesh" in n}
    return out


def meshes(asset_id, *parts):
    """The imported static meshes of a model whose own names contain one of `parts` (all without `parts`), sorted by name."""
    found, names = {}, node_names(asset_id)
    for path in assets.list_assets(f"{ART}/{asset_id}/Mesh", recursive=True, include_folder=False):
        obj = unreal.load_asset(path)
        if isinstance(obj, unreal.StaticMesh):
            name = names.get(obj.get_name(), obj.get_name())
            if not parts or any(p in name for p in parts):
                found[name] = obj
    if not found:
        raise RuntimeError(f"no meshes {asset_id} {parts}")
    return [found[k] for k in sorted(found)]


# --- Materials ------------------------------------------------------------------------------------------------------------------
def new_material(name):
    path = f"{MAT}/{name}"
    if assets.does_asset_exist(path):
        assets.delete_asset(path)
    return unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, MAT, unreal.Material, unreal.MaterialFactoryNew())


def expr(mat, cls, x, y, **props):
    e = MEL.create_material_expression(mat, cls, x, y)
    for k, v in props.items():
        e.set_editor_property(k, v)
    return e


def scalar(mat, name, value, x, y):
    return expr(mat, unreal.MaterialExpressionScalarParameter, x, y, parameter_name=name, default_value=value)


def vector(mat, name, rgb, x, y):
    return expr(mat, unreal.MaterialExpressionVectorParameter, x, y, parameter_name=name,
                default_value=unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0))


def custom_input(name):
    """A Custom node input (the struct has no keyword constructor in Python, so its field is set by name)."""
    ci = unreal.CustomInput()
    ci.set_editor_property("input_name", name)
    return ci


def link(a, b, b_input, a_output=""):
    if not MEL.connect_material_expressions(a, a_output, b, b_input):
        raise RuntimeError(f"connect failed: {a.get_name()}.{a_output} -> {b.get_name()}.{b_input}")


def to_prop(a, prop, a_output=""):
    if not MEL.connect_material_property(a, a_output, prop):
        raise RuntimeError(f"property connect failed: {a.get_name()} -> {prop}")


def texture_sample(mat, texture, uv, x, y, normal=False):
    t = expr(mat, unreal.MaterialExpressionTextureSample, x, y, texture=texture)
    if normal:
        t.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    elif texture.get_editor_property("compression_settings") == unreal.TextureCompressionSettings.TC_MASKS:
        t.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    elif not texture.get_editor_property("srgb"):
        t.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    link(uv, t, "UVs")
    return t


def finish(mat, usages=()):
    MEL.layout_material_expressions(mat)
    for usage in usages:
        MEL.set_base_material_usage(mat, usage, True)
    MEL.recompile_material(mat)
    assets.save_loaded_asset(mat)
    return mat


NANITE = unreal.MaterialUsage.MATUSAGE_NANITE
INSTANCED = unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES


NOISE = """
float2 P = Pos.xy / Scale;
float total = 0.0; float amp = 0.55;
for (int k = 0; k < 4; k++)
{
    float2 i = floor(P); float2 f = frac(P); f = f * f * (3.0 - 2.0 * f);
    float4 h = frac(sin(float4(dot(i, float2(127.1, 311.7)), dot(i + float2(1, 0), float2(127.1, 311.7)),
                               dot(i + float2(0, 1), float2(127.1, 311.7)), dot(i + float2(1, 1), float2(127.1, 311.7)))) * 43758.5453);
    total += amp * lerp(lerp(h.x, h.y, f.x), lerp(h.z, h.w, f.x), f.y);
    amp *= 0.5; P = P * 2.03 + 17.3;
}
"""


def gltf_materials(asset_id):
    """Material name -> {"diff", "nor", "arm": file stem of the map} of a model, read from its glTF."""
    path = glob.glob(os.path.join(PROJECT, "ArtSource", "polyhaven", asset_id, "*k.gltf"))[0]
    data = json.load(open(path, encoding="utf-8"))

    def stem(ref):
        uri = data["images"][data["textures"][ref["index"]]["source"]]["uri"]
        return os.path.splitext(os.path.basename(uri))[0]

    return {m["name"]: {"diff": stem(m["pbrMetallicRoughness"]["baseColorTexture"]), "nor": stem(m["normalTexture"]),
                        "arm": stem(m["pbrMetallicRoughness"]["metallicRoughnessTexture"])} for m in data["materials"]}


# Everything PCG spawns can rise out of the ground (Sunk 1 to 0, driven per cell by the director; each instance a little
# later than the next) and, if it is a plant, sways a little. Both only move vertices: instances, collision and navigation
# are where PCG put them from the first moment.
MOTION = """
float g = saturate((1.0 - Sunk) * 1.7 - R * 0.7); g = g * g * (3.0 - 2.0 * g);
float h = max(P.z - O.z, 0.0);
float2 gust = float2(1.0, 0.45) * (sin(T * 0.85 + O.x * 0.004 + O.y * 0.003) * 0.7 + 0.6 * sin(T * 1.9 + O.y * 0.011));
float3 sway = float3(gust * h * h * Bend, 0.0);
sway += float3(sin(T * 2.7 + P.x * 0.05), cos(T * 3.1 + P.y * 0.05), sin(T * 2.3 + P.x * 0.04)) * Flutter * saturate(h / 40.0);
return (O - P) * (1.0 - g) + sway * g;
"""


def add_motion(m, bend, flutter):
    zero = expr(m, unreal.MaterialExpressionConstant3Vector, -1700, 1200, constant=unreal.LinearColor(0, 0, 0, 0))
    pivot = expr(m, unreal.MaterialExpressionTransformPosition, -1500, 1200,
                 transform_source_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_INSTANCE,
                 transform_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD)
    link(zero, pivot, "")
    move = expr(m, unreal.MaterialExpressionCustom, -900, 1200, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, code=MOTION,
                inputs=[custom_input(k) for k in ("P", "O", "T", "R", "Sunk", "Bend", "Flutter")])
    link(expr(m, unreal.MaterialExpressionWorldPosition, -1500, 1050,
              world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS), move, "P")
    link(pivot, move, "O")
    link(expr(m, unreal.MaterialExpressionTime, -1500, 1350), move, "T")
    link(expr(m, unreal.MaterialExpressionPerInstanceRandom, -1500, 1450), move, "R")
    sunk = scalar(m, "Sunk", 0.0, -1500, 1550)      # custom primitive data 0: set per component, 0 where nothing sets it
    sunk.set_editor_property("use_custom_primitive_data", True)
    sunk.set_editor_property("primitive_data_index", 0)
    link(sunk, move, "Sunk")
    link(scalar(m, "Bend", bend, -1500, 1650), move, "Bend")
    link(scalar(m, "Flutter", flutter, -1500, 1750), move, "Flutter")
    to_prop(move, unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)


# Moss on what lies in the shade for years: thick on top faces, broken up by noise.
MOSS = """
float up = saturate((N.z - 0.25) * 1.8);
float m = saturate((up * (0.35 + 1.3 * total) - 0.32) * 3.2) * Amount;
float lum = dot(C, float3(0.3, 0.59, 0.11));
float3 green = lerp(float3(0.030, 0.052, 0.010), float3(0.085, 0.120, 0.022), saturate(total * 1.4 - 0.2)) * (0.55 + 2.2 * lum);
return float4(lerp(C * Tint, green, m), m);
"""


# The tall firs' own trunk maps are stretched thin a few metres up. Their scan also has a tiling close-up of the same bark:
# projected from the side (world space, two directions) it adds the scales, in colour and in the normal.
BARK_MIX = "float3 n = abs(N); return smoothstep(0.35, 0.65, n.y / max(n.x + n.y, 0.001));"
BARK_COLOR = "return C * lerp(1.0, clamp(B / float3(0.065, 0.055, 0.040), 0.25, 2.6), 0.85) * 1.15;"
BARK_NORMAL = "return normalize(float3(N.xy + B.xy * 1.3, max(N.z, 0.2)));"


def add_bark(m, stem, diff, nor):
    """(colour, normal) of a trunk with the tiling bark mixed in."""
    wp = expr(m, unreal.MaterialExpressionWorldPosition, -2300, -1500,
              world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS)
    mix = expr(m, unreal.MaterialExpressionCustom, -1700, -1700, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT1, code=BARK_MIX,
               inputs=[custom_input("N")])
    link(expr(m, unreal.MaterialExpressionVertexNormalWS, -2000, -1700), mix, "N")
    uvs = []
    for i, axes in enumerate(("P.yz", "P.xz")):
        uv = expr(m, unreal.MaterialExpressionCustom, -2000, -1500 + 200 * i, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT2,
                  code=f"return {axes} / 95.0;", inputs=[custom_input("P")])
        link(wp, uv, "P")
        uvs.append(uv)
    out = []
    for source, suffix, code, normal in ((diff, "diff_2k", BARK_COLOR, False), (nor, "nor_gl_2k", BARK_NORMAL, True)):
        blend = expr(m, unreal.MaterialExpressionLinearInterpolate, -1100, -1500)
        for uv, pin in zip(uvs, "AB"):
            link(texture_sample(m, tex(stem + suffix), uv, -1500, -1500, normal=normal), blend, pin, "RGB")
        link(mix, blend, "Alpha")
        e = expr(m, unreal.MaterialExpressionCustom, -900, -1500, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, code=code,
                 inputs=[custom_input("N" if normal else "C"), custom_input("B")])
        link(source, e, "N" if normal else "C", "RGB")
        link(blend, e, "B")
        out.append(e)
    return out


def make_model(name, asset_id, maps, alpha=None, tint=(1.0, 1.0, 1.0), glow=0.0, moss=0.0, bend=0.0, flutter=0.0, cutoff=0.4,
               bark=None):
    """One material of a model from its own maps: colour x tint, normal, packed AO/roughness; a cut-out mask makes it
    two-sided foliage that light shines through (`glow`); `moss` covers its top faces."""
    m = new_material(name)
    base = f"{asset_id}/Maps/"
    uv = expr(m, unreal.MaterialExpressionTextureCoordinate, -1700, 0)
    diff = texture_sample(m, tex(base + maps["diff"]), uv, -1300, -400)
    nor = texture_sample(m, tex(base + maps["nor"]), uv, -1300, 0, normal=True)
    arm = texture_sample(m, tex(base + maps["arm"]), uv, -1300, 400)
    colour_pin = normal_pin = "RGB"
    if bark:
        diff, nor = add_bark(m, bark, diff, nor)
        colour_pin = normal_pin = ""
    tone = vector(m, "Tint", tint, -1300, -650)
    if moss > 0.0:
        colour = expr(m, unreal.MaterialExpressionCustom, -700, -400, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT4,
                      code=NOISE + MOSS, inputs=[custom_input(k) for k in ("Pos", "Scale", "C", "Tint", "N", "Amount")])
        link(expr(m, unreal.MaterialExpressionWorldPosition, -1300, -900), colour, "Pos")
        link(scalar(m, "MossScale", 34.0, -1300, -800), colour, "Scale")
        link(expr(m, unreal.MaterialExpressionVertexNormalWS, -1300, -1000), colour, "N")
        link(scalar(m, "MossAmount", moss, -1300, -1100), colour, "Amount")
        link(diff, colour, "C", colour_pin)
        link(tone, colour, "Tint")
        rgb = expr(m, unreal.MaterialExpressionComponentMask, -400, -400, r=True, g=True, b=True, a=False)
        link(colour, rgb, "")
    else:
        rgb = expr(m, unreal.MaterialExpressionMultiply, -700, -400)
        link(diff, rgb, "A", colour_pin)
        link(tone, rgb, "B")
    to_prop(rgb, unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(nor, unreal.MaterialProperty.MP_NORMAL, normal_pin)
    to_prop(arm, unreal.MaterialProperty.MP_AMBIENT_OCCLUSION, "R")
    to_prop(arm, unreal.MaterialProperty.MP_ROUGHNESS, "G")
    if alpha:
        m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
        m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
        m.set_editor_property("two_sided", True)
        m.set_editor_property("opacity_mask_clip_value", cutoff)
        to_prop(texture_sample(m, tex(base + alpha), uv, -1300, 800), unreal.MaterialProperty.MP_OPACITY_MASK, "R")
        through = expr(m, unreal.MaterialExpressionMultiply, -400, -150, const_b=glow)
        link(rgb, through, "A")
        to_prop(through, unreal.MaterialProperty.MP_SUBSURFACE_COLOR)
    add_motion(m, bend, flutter)
    return finish(m, (NANITE, INSTANCED))


def dress_model(asset_id, **options):
    """Gives every material slot of a model's meshes its own material, on the asset, so PCG's instances get it too."""
    materials = {}
    alpha_of = options.pop("alpha", {})
    for slot, maps in gltf_materials(asset_id).items():
        extra = dict(options)
        if slot in alpha_of:
            extra["alpha"] = alpha_of[slot]
            extra.pop("moss", None)
        else:
            for k in ("glow", "flutter", "cutoff"):
                extra.pop(k, None)
            if alpha_of:
                extra.pop("tint", None)      # the tint is the leaves'; bark keeps the scan's colour
            if asset_id == "fir_tree_01" and "trunk" in slot:
                extra["bark"] = "fir_tree_01/Maps/fir_tree_01_bark_"
        materials[slot] = make_model(f"M_SC_{slot}", asset_id, maps, **extra)
    for mesh in meshes(asset_id):
        slots = list(mesh.get_editor_property("static_materials"))
        for i, s in enumerate(slots):
            wanted = str(s.material_slot_name)
            match = [materials[k] for k in materials if k == wanted] or [materials[k] for k in materials if k in wanted or wanted in k]
            if not match:
                raise RuntimeError(f"{mesh.get_name()}: slot {wanted} not in {sorted(materials)}")
            mesh.set_material(i, match[0])
        assets.save_loaded_asset(mesh)


GROUND = """
const float Swing = %(swing).1f; const float Wave = %(wave).1f;
float d = abs(Pos.y - Swing * sin(Pos.x / Wave)) + (total - 0.5) * 95.0;
float trail = 1.0 - smoothstep(85.0, 165.0, d);
float rut = smoothstep(20.0, 55.0, d) * (1.0 - smoothstep(75.0, 105.0, d));
float wide = 0.5 + 0.5 * sin(Pos.x * 0.0021 + 3.0 * sin(Pos.y * 0.0013)) * sin(Pos.y * 0.0027 + 1.7);
// Which of the two samples shows changes every half metre at random, and far away both calm down towards their mean colour:
// otherwise the scan's dark twigs line up in rows across the bare ground.
float2 q = Pos.xy / 52.0; float2 qi = floor(q); float2 qf = frac(q); qf = qf * qf * (3.0 - 2.0 * qf);
float4 qh = frac(sin(float4(dot(qi, float2(269.5, 183.3)), dot(qi + float2(1, 0), float2(269.5, 183.3)),
                            dot(qi + float2(0, 1), float2(269.5, 183.3)), dot(qi + float2(1, 1), float2(269.5, 183.3)))) * 24634.6345);
float pick = lerp(lerp(qh.x, qh.y, qf.x), lerp(qh.z, qh.w, qf.x), qf.y);
float3 leaves = lerp(LeafA, LeafB, smoothstep(0.40, 0.60, pick * 0.7 + total * 0.3));
leaves = lerp(leaves, float3(%(mean)s) * (0.75 + 0.5 * pick), saturate((Depth - 900.0) / 2600.0) * 0.62);
leaves *= float3(0.62, 0.62, 0.56) * lerp(0.62, 1.05, total);
float lum = dot(leaves, float3(0.3, 0.59, 0.11));
float moss = saturate((total * 0.75 + wide * 0.45 - 0.50) * 3.4) * (1.0 - trail);
float3 green = lerp(float3(0.026, 0.044, 0.009), float3(0.070, 0.098, 0.019), total) * (0.5 + 5.0 * lum);
float3 floorCol = lerp(leaves, green, moss * 0.85);
float3 path = Dirt * float3(0.54, 0.50, 0.45) * lerp(1.0, 0.72, rut);
return float4(lerp(floorCol, path, trail), trail);
"""


def make_ground():
    """The forest floor on world UVs: needles and twigs (two sizes and directions of one scan, mixed, so it never visibly
    repeats), moss in broad patches, and a trodden dirt trail along layout.trail_y."""
    m = new_material("M_SC_ForestFloor")
    wp = expr(m, unreal.MaterialExpressionWorldPosition, -2300, 0)

    def uv(code, y):
        e = expr(m, unreal.MaterialExpressionCustom, -2000, y, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT2, code=code, inputs=[custom_input("P")])
        link(wp, e, "P")
        return e

    a = uv("return P.xy / 175.0;", -400)
    b = uv("return float2(0.62 * P.x - 0.785 * P.y, 0.785 * P.x + 0.62 * P.y) / 268.0;", 0)
    c = uv("return P.xy / 330.0;", 400)
    leaf, dirt = "forest_leaves_04/Maps/forest_leaves_04_", "forest_ground_04/Maps/forest_ground_04_"
    shade = expr(m, unreal.MaterialExpressionCustom, -900, -300, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT4,
                 code=NOISE + GROUND % {"swing": layout.SWING, "wave": layout.WAVE, "mean": "0.2361, 0.1248, 0.0529"},
                 inputs=[custom_input(k) for k in ("Pos", "Scale", "LeafA", "LeafB", "Dirt", "Depth")])
    link(wp, shade, "Pos")
    link(expr(m, unreal.MaterialExpressionPixelDepth, -1300, 1050), shade, "Depth")
    link(scalar(m, "PatchScale", 240.0, -1300, 900), shade, "Scale")
    link(texture_sample(m, tex(leaf + "diff_4k"), a, -1500, -700), shade, "LeafA", "RGB")
    link(texture_sample(m, tex(leaf + "diff_4k"), b, -1500, -450), shade, "LeafB", "RGB")
    link(texture_sample(m, tex(dirt + "diff_4k"), c, -1500, -200), shade, "Dirt", "RGB")
    rgb = expr(m, unreal.MaterialExpressionComponentMask, -500, -300, r=True, g=True, b=True, a=False)
    trail = expr(m, unreal.MaterialExpressionComponentMask, -500, -100, r=False, g=False, b=False, a=True)
    link(shade, rgb, "")
    link(shade, trail, "")
    to_prop(rgb, unreal.MaterialProperty.MP_BASE_COLOR)
    normal = expr(m, unreal.MaterialExpressionLinearInterpolate, -300, 100)
    link(texture_sample(m, tex(leaf + "nor_gl_4k"), a, -1500, 100, normal=True), normal, "A", "RGB")
    link(texture_sample(m, tex(dirt + "nor_gl_4k"), c, -1500, 350, normal=True), normal, "B", "RGB")
    link(trail, normal, "Alpha")
    to_prop(normal, unreal.MaterialProperty.MP_NORMAL)
    rough = expr(m, unreal.MaterialExpressionLinearInterpolate, -300, 400, const_a=0.92, const_b=0.68)   # the trail is damp
    link(trail, rough, "Alpha")
    to_prop(rough, unreal.MaterialProperty.MP_ROUGHNESS)
    return finish(m, (NANITE,))


POINT = """
float2 p = abs(UV - 0.5) * 2.0;
float box = length(max(p - 0.52, 0.0)) - 0.30;
float body = saturate(-box * 14.0);
float rim = body * saturate(1.0 - abs(box + 0.07) * 14.0);
float shape = body * 0.34 + rim * 0.9;
float swept = saturate((Sweep - Dist) * 9.0);
float front = swept * saturate(1.0 - (Sweep - Dist) * 3.2) * step(0.001, Sweep) * step(Sweep, 1.249);
float wrong = Before * (1.0 - After);
float wait = Reveal * Before * (1.0 - swept);
float done = swept * After;
float breathe = 0.86 + 0.14 * sin(T * 2.2 + Rnd * 1.5);
float3 amber = lerp(WaitColor, WrongColor, wrong) * (1.0 + 1.1 * wrong) * breathe;
float3 rgb = amber * wait + AfterColor * done * (0.55 + 1.6 * front) * AfterGlow;
float a = shape * saturate(wait * lerp(0.62, 1.0, wrong) + done * lerp(0.45, 0.72, AfterGlow) + front * 0.3) * (1.0 + 0.35 * Edge);
return float4(rgb * Glow, saturate(a) * Strength);
"""


def make_points():
    """One painted point: a small rounded frame on the ground, whose colour and strength follow the cell's state (parameters
    from the director) and its own two readings of the navmesh (instance data)."""
    m = new_material("M_SC_NavPoint")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    e = expr(m, unreal.MaterialExpressionCustom, -500, 0, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT4, code=POINT,
             inputs=[custom_input(k) for k in ("UV", "T", "Before", "After", "Dist", "Rnd", "Edge", "Reveal", "Sweep", "Strength", "AfterGlow",
                                               "Glow", "WaitColor", "WrongColor", "AfterColor")])
    link(expr(m, unreal.MaterialExpressionTextureCoordinate, -1300, -200), e, "UV")
    link(expr(m, unreal.MaterialExpressionTime, -1300, -100), e, "T")
    for i, k in enumerate(("Before", "After", "Dist", "Rnd", "Edge")):
        link(expr(m, unreal.MaterialExpressionPerInstanceCustomData, -1300, 100 * i, data_index=i, const_default_value=0.0), e, k)
    for i, (k, v) in enumerate((("Reveal", 0.0), ("Sweep", 0.0), ("Strength", 1.0), ("AfterGlow", 1.0), ("Glow", POINT_GLOW))):
        link(scalar(m, k, v, -900, 100 * i), e, k)
    for i, (k, rgb) in enumerate((("WaitColor", (1.0, 0.42, 0.04)), ("WrongColor", (1.0, 0.03, 0.01)), ("AfterColor", (0.10, 1.0, 0.42)))):
        link(vector(m, k, rgb, -900, 600 + 100 * i), e, k)
    rgb = expr(m, unreal.MaterialExpressionComponentMask, -200, 0, r=True, g=True, b=True, a=False)
    alpha = expr(m, unreal.MaterialExpressionComponentMask, -200, 150, r=False, g=False, b=False, a=True)
    link(e, rgb, "")
    link(e, alpha, "")
    to_prop(rgb, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    to_prop(alpha, unreal.MaterialProperty.MP_OPACITY)
    return finish(m, (INSTANCED,))


def make_lamp():
    """A post's lamp glass: dark until the cell has content, then the director's colour."""
    m = new_material("M_SC_Lamp")
    e = expr(m, unreal.MaterialExpressionCustom, -400, 0, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, code="return C * G * Strength;",
             inputs=[custom_input("C"), custom_input("G"), custom_input("Strength")])
    link(vector(m, "Color", (1.0, 0.4, 0.03), -800, 0), e, "C")
    link(scalar(m, "Glow", 0.0, -800, 150), e, "G")
    link(scalar(m, "Strength", LAMP_GLOW, -800, 250), e, "Strength")
    to_prop(e, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    to_prop(vector(m, "Glass", (0.06, 0.065, 0.06), -400, 200), unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(scalar(m, "Roughness", 0.25, -400, 300), unreal.MaterialProperty.MP_ROUGHNESS)
    return finish(m)


def make_wood():
    """Weathered timber for the posts, on world UVs so a stretched cube keeps its grain's size."""
    m = new_material("M_SC_Post")
    wp = expr(m, unreal.MaterialExpressionWorldPosition, -1700, 0)
    normal = expr(m, unreal.MaterialExpressionVertexNormalWS, -1700, 150)
    uv = expr(m, unreal.MaterialExpressionCustom, -1400, 0, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT2,
              code="float3 a = abs(N); float3 q = P / 130.0; return a.z > max(a.x, a.y) ? q.xy : (a.x > a.y ? float2(q.z, q.y) : float2(q.z, q.x));",
              inputs=[custom_input("P"), custom_input("N")])
    link(wp, uv, "P")
    link(normal, uv, "N")
    stem = "brown_planks_05/Maps/brown_planks_05_"
    mul = expr(m, unreal.MaterialExpressionMultiply, -500, -200)
    link(texture_sample(m, tex(stem + "diff_2k"), uv, -1000, -200), mul, "A", "RGB")
    link(vector(m, "Tint", (0.62, 0.58, 0.54), -1000, -400), mul, "B")
    to_prop(mul, unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(texture_sample(m, tex(stem + "nor_gl_2k"), uv, -1000, 100, normal=True), unreal.MaterialProperty.MP_NORMAL, "RGB")
    to_prop(texture_sample(m, tex(stem + "rough_2k"), uv, -1000, 400), unreal.MaterialProperty.MP_ROUGHNESS, "R")
    return finish(m)


def make_hiker():
    """The hiker's clothes: the mannequin's own maps with its light panels dyed, one material per mesh slot."""
    out = []
    for slot in unreal.load_asset(f"{MANNY}/Meshes/SKM_Manny_Simple").get_editor_property("materials"):
        number = "01" if "_01" in slot.material_interface.get_name() else "02"
        stem = f"{MANNY}/Textures/Manny/T_Manny_{number}"
        normal_map = f"{stem}_BN" if assets.does_asset_exist(f"{stem}_BN") else f"{stem}_N"
        m = new_material(f"M_SC_Hiker_{number}")
        uv = expr(m, unreal.MaterialExpressionTextureCoordinate, -1500, 0)
        dye = expr(m, unreal.MaterialExpressionCustom, -600, -300, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3,
                   code="float lum = dot(C, float3(0.3, 0.59, 0.11));\n"
                        "return lerp(C, T * clamp(lum / 0.42, 0.35, 1.45), smoothstep(0.10, 0.26, lum) * 0.94);",
                   inputs=[custom_input("C"), custom_input("T")])
        link(texture_sample(m, unreal.load_asset(f"{stem}_D"), uv, -1100, -300), dye, "C", "RGB")
        link(vector(m, "Dye", HIKER_COLOR, -1100, -600), dye, "T")
        to_prop(dye, unreal.MaterialProperty.MP_BASE_COLOR)
        packed = texture_sample(m, unreal.load_asset(f"{stem}_MRA"), uv, -1100, 300)      # metal, roughness, occlusion
        to_prop(packed, unreal.MaterialProperty.MP_METALLIC, "R")
        to_prop(packed, unreal.MaterialProperty.MP_ROUGHNESS, "G")
        to_prop(packed, unreal.MaterialProperty.MP_AMBIENT_OCCLUSION, "B")
        to_prop(texture_sample(m, unreal.load_asset(normal_map), uv, -1100, 0, normal=True), unreal.MaterialProperty.MP_NORMAL, "RGB")
        out.append(finish(m, (unreal.MaterialUsage.MATUSAGE_SKELETAL_MESH,)))
    return out
def make_sky():
    """Unlit sky dome: the HDRI cube map seen along the view direction, rotated by Yaw."""
    m = new_material("M_SC_Sky")
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", True)
    m.set_editor_property("is_sky", True)
    cam = expr(m, unreal.MaterialExpressionCameraVectorWS, -900, 0)
    yaw = scalar(m, "YawDegrees", SKY_YAW, -900, 150)
    rot = expr(m, unreal.MaterialExpressionCustom, -600, 0, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3,
               code="float s = sin(radians(Yaw)); float c = cos(radians(Yaw)); float3 d = -Dir;\n"
                    "return float3(c * d.x - s * d.y, s * d.x + c * d.y, d.z);",
               inputs=[custom_input("Dir"), custom_input("Yaw")])
    link(cam, rot, "Dir")
    link(yaw, rot, "Yaw")
    cube = expr(m, unreal.MaterialExpressionTextureSampleParameterCube, -300, 0, parameter_name="Sky", texture=tex(HDRI))
    link(rot, cube, "UVs")
    gain = scalar(m, "Intensity", SKY_INTENSITY, -300, 250)
    mul = expr(m, unreal.MaterialExpressionMultiply, 0, 0)
    # The photographed sun disc is thousands of times brighter than the sky; the DirectionalLight already gives that light,
    # so the disc is capped, else the SkyLight would add a second, shadowless sun.
    cap = expr(m, unreal.MaterialExpressionCustom, -150, 0, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, code="return min(C, 6.0);",
               inputs=[custom_input("C")])
    link(cube, cap, "C", "RGB")
    link(cap, mul, "A")
    link(gain, mul, "B")
    to_prop(mul, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return finish(m)


# --- Actors -------------------------------------------------------------------------------------------------------------------
def spawn(cls, loc, rot=(0.0, 0.0, 0.0), label=None, folder=None):
    a = actors.spawn_actor_from_class(cls, unreal.Vector(*loc), unreal.Rotator(roll=rot[0], pitch=rot[1], yaw=rot[2]))
    if label:
        a.set_actor_label(label)
    if folder:
        a.set_folder_path(folder)
    return a


def place(static_mesh, loc, yaw=0.0, scale=1.0, label=None, folder="Dressing", materials=None, shadows=True, pitch=0.0, roll=0.0):
    a = spawn(unreal.StaticMeshActor, loc, (roll, pitch, yaw), label, folder)
    c = a.static_mesh_component
    c.set_mobility(unreal.ComponentMobility.STATIC)
    c.set_static_mesh(static_mesh)
    c.set_world_scale3d(unreal.Vector(scale, scale, scale) if not isinstance(scale, tuple) else unreal.Vector(*scale))
    # By profile name: that also switches off the mesh's own default collision (UStaticMeshComponent::SetCollisionProfileName),
    # which would otherwise win, block the project's visibility traces and hole the navmesh.
    c.set_collision_profile_name("NoCollision")
    c.set_editor_property("cast_shadow", shadows)
    for i, mat in (materials or {}).items():
        c.set_material(i, mat)
    COUNTS[folder] = COUNTS.get(folder, 0) + 1
    return a




# --- The forest around the cells ----------------------------------------------------------------------------------------------
class Scatter:
    """Collects instance transforms per mesh; the director plants them (one instanced component per mesh)."""

    def __init__(self, seed):
        self.rnd = random.Random(seed)
        self.places = {}
        self.trunks = []

    def add(self, mesh, x, y, scale, sink=0.0, tilt=0.0, z=None, flat=1.0):
        rot = unreal.Rotator(roll=self.rnd.uniform(-tilt, tilt), pitch=self.rnd.uniform(-tilt, tilt), yaw=self.rnd.uniform(0, 360))
        ground = layout.height(x, y) if z is None else z
        t = unreal.Transform(location=unreal.Vector(x, y, ground - sink), rotation=rot, scale=unreal.Vector(scale, scale, scale * flat))
        self.places.setdefault(mesh.get_path_name(), (mesh, []))[1].append(t)

    def free(self, x, y, room):
        return all((x - a) ** 2 + (y - b) ** 2 > (room + r) ** 2 for a, b, r in self.trunks)

    def entries(self):
        out = []
        for _, (mesh, transforms) in sorted(self.places.items()):
            e = unreal.NRShowcaseScatter()
            e.set_editor_property("mesh", mesh)
            e.set_editor_property("places", transforms)
            out.append(e)
            log(f"scatter {mesh.get_name()}: {len(transforms)}")
        return out


def away(x, y):
    """Distance (cm) from the trail's centre line, and whether the place is outside every cell."""
    return abs(y - layout.trail_y(x)), not layout.in_cell(x, y, 60.0)


def forest():
    s = Scatter(2026)
    r = s.rnd
    tall, medium, small = meshes("fir_tree_01"), meshes("fir_sapling_medium"), meshes("fir_sapling")
    ferns, grass = meshes("fern_02"), meshes("grass_medium_01", "_small_", "_mid_", "_large_", "_tall_")
    boulders, rocks = meshes("rock_moss_set_01"), meshes("rock_moss_set_02")
    stumps, logs, twigs = meshes("tree_stump_01") + meshes("tree_stump_02"), meshes("dead_tree_trunk"), meshes("dry_branches_medium_01")

    def spot(reach_x, reach_y, near):
        """A random place outside the cells, `near` cm or more from the trail; denser towards the trail."""
        while True:
            x = r.uniform(-reach_x, reach_x)
            y = r.choice((-1, 1)) * reach_y * r.random() ** 1.25
            d, outside = away(x, y)
            if outside and d > near:
                return x, y

    # The tall firs: the walls of the valley. A few stand right behind the cells, the rest climb the hills into the mist.
    for _ in range(FOREST["tall"]):
        x, y = spot(12500, 9500, 420)
        if s.free(x, y, 190):
            s.trunks.append((x, y, 60))
            s.add(r.choice(tall), x, y, r.uniform(1.15, 1.75), sink=12, tilt=1.5)
    for _ in range(FOREST["medium"]):
        x, y = spot(11500, 7600, 330)
        if s.free(x, y, 130):
            s.trunks.append((x, y, 50))
            s.add(r.choice(medium), x, y, r.uniform(0.7, 1.5), sink=6, tilt=2)
    for _ in range(FOREST["boulders"]):
        x, y = spot(11000, 6500, 420)
        if s.free(x, y, 150):
            s.trunks.append((x, y, 120))
            s.add(r.choice(boulders), x, y, r.uniform(0.6, 1.5), sink=25, tilt=9)
    for _ in range(FOREST["small"]):
        x, y = spot(9500, 5200, 240)
        s.add(r.choice(small), x, y, r.uniform(0.7, 1.9), sink=2, tilt=4)
    for _ in range(FOREST["ferns"]):
        x, y = spot(9800, 5200, 190)
        s.add(r.choice(ferns), x, y, r.uniform(0.8, 1.7), sink=2, tilt=7)
    for _ in range(FOREST["rocks"]):
        x, y = spot(9500, 5200, 210)
        s.add(r.choice(rocks), x, y, r.uniform(0.25, 1.1), sink=6, tilt=10)
    for _ in range(FOREST["stumps"]):
        x, y = spot(9000, 4600, 330)
        if s.free(x, y, 120):
            s.trunks.append((x, y, 90))
            s.add(r.choice(stumps), x, y, r.uniform(0.7, 1.1), sink=8, tilt=3)
    for _ in range(FOREST["logs"]):
        x, y = spot(9000, 4800, 420)
        s.add(r.choice(logs), x, y, r.uniform(0.9, 2.0), sink=2, tilt=4)
    # Twigs and grass lie everywhere, also on the cells' bare ground and along the trail's edge.
    for _ in range(FOREST["twigs"]):
        x, y = r.uniform(-8500, 8500), r.uniform(-3600, 3600)
        if away(x, y)[0] > 95:
            s.add(r.choice(twigs), x, y, r.uniform(0.5, 1.3), sink=1, tilt=8)
    for _ in range(FOREST["grass"]):
        x = r.uniform(-9000, 9000)
        if r.random() < 0.55:
            y = layout.trail_y(x) + r.choice((-1, 1)) * (118 + abs(r.gauss(0, 65)))      # the trail's shoulders
        else:
            y = r.uniform(-4200, 4200)
        if away(x, y)[0] > 105:
            s.add(r.choice(grass), x, y, r.uniform(0.9, 2.0), sink=1, tilt=6)
    return s.entries()


# --- The director and the map -------------------------------------------------------------------------------------------------
def cell_meshes():
    """What PCG picks from, one equal share per entry (NRGraphFactory). 40 shares: what blocks a walker (firs, rocks, stumps,
    a fallen trunk) 13, the undergrowth 27."""
    tall = meshes("fir_tree_01", "_c_")
    medium, small = meshes("fir_sapling_medium"), meshes("fir_sapling")
    ferns, rocks = meshes("fern_02"), meshes("rock_moss_set_02", "rock08", "rock09", "rock10", "rock12")      # up to 2.2 m: larger ones run into the trees
    grass = meshes("grass_medium_01", "_large_", "_mid_")
    return (tall + medium + small + small[:2] + rocks + rocks[1:3] + meshes("tree_stump_01") + meshes("tree_stump_02") + meshes("dead_tree_trunk")
            + ferns * 4 + ferns[:1] + (grass * 2)[:5])


def director(mats):
    d = spawn(unreal.NRShowcaseDirector, (0, 0, 300.0), label="Director", folder="Showcase")
    cube = unreal.load_asset("/Engine/BasicShapes/Cube")
    values = {"cell_size": layout.CELL, "columns": layout.COLUMNS, "trail_half_width": layout.TRAIL_HALF, "trail_swing": layout.SWING,
              "trail_wave": layout.WAVE, "cell_meshes": cell_meshes(), "spacing": 200.0, "jitter": 80.0, "points_base": mats["points"],
              "post_mesh": cube, "post_material": mats["post"], "lamp_base": mats["lamp"], "lamp_candela": LAMP_CANDELA,
              "walk_anim": unreal.load_asset(f"{MANNY}/Anims/Unarmed/Walk/MF_Unarmed_Walk_Fwd"), "scatter": forest(), **LIVE}
    for prop, value in values.items():
        d.set_editor_property(prop, value)
    hiker = d.get_editor_property("hiker")
    hiker.set_skeletal_mesh_asset(unreal.load_asset(f"{MANNY}/Meshes/SKM_Manny_Simple"))
    for i, mat in enumerate(mats["hiker"]):
        hiker.set_material(i, mat)


def build_map(mats):
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if assets.does_asset_exist(MAP):
        assets.delete_asset(MAP)
    if not les.new_level(MAP):
        raise RuntimeError("new_level failed")

    sky = place(unreal.load_asset("/Engine/BasicShapes/Sphere"), (0, 0, 0), scale=200000.0, label="SkyDome", folder="Lighting",
                materials={0: mats["sky"]}, shadows=False)
    sky.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)
    skylight = spawn(unreal.SkyLight, (0, 0, 2000), label="SkyLight", folder="Lighting")
    slc = skylight.light_component
    slc.set_mobility(unreal.ComponentMobility.MOVABLE)
    slc.set_editor_property("source_type", unreal.SkyLightSourceType.SLS_CAPTURED_SCENE)
    slc.set_editor_property("real_time_capture", True)
    slc.set_editor_property("intensity", SKYLIGHT_INTENSITY)
    slc.set_editor_property("volumetric_scattering_intensity", 1.0)
    sun = spawn(unreal.DirectionalLight, (0, 0, 1500), (0.0, -SUN_ELEVATION, SUN_AZIMUTH + 180.0), label="Sun", folder="Lighting")
    sc = sun.light_component
    sc.set_mobility(unreal.ComponentMobility.MOVABLE)
    sc.set_editor_property("intensity", SUN_LUX)
    sc.set_editor_property("use_temperature", True)
    sc.set_editor_property("temperature", SUN_KELVIN)
    sc.set_editor_property("light_source_angle", 0.8)
    sc.set_editor_property("volumetric_scattering_intensity", SUN_FOG)
    sc.set_editor_property("dynamic_shadow_distance_movable_light", 16000.0)
    fog = spawn(unreal.ExponentialHeightFog, (0, 0, 0), label="HeightFog", folder="Lighting")
    fc = fog.component
    fc.set_editor_property("fog_density", FOG_DENSITY)
    fc.set_editor_property("fog_height_falloff", FOG_FALLOFF)
    fc.set_editor_property("fog_inscattering_luminance", unreal.LinearColor(*FOG_COLOR, 1.0))
    fc.set_editor_property("directional_inscattering_luminance", unreal.LinearColor(*FOG_SUN_COLOR, 1.0))
    fc.set_editor_property("directional_inscattering_exponent", 6.0)
    fc.set_editor_property("directional_inscattering_start_distance", 1500.0)
    fc.set_editor_property("fog_max_opacity", FOG_MAX_OPACITY)
    fc.set_editor_property("fog_cutoff_distance", 100000.0)      # the sky dome keeps its own haze
    fc.set_editor_property("enable_volumetric_fog", True)
    fc.set_editor_property("volumetric_fog_scattering_distribution", 0.72)
    fc.set_editor_property("volumetric_fog_extinction_scale", VOL_EXTINCTION)
    fc.set_editor_property("volumetric_fog_distance", 9000.0)
    ppv = spawn(unreal.PostProcessVolume, (0, 0, 0), label="PostProcess", folder="Lighting")
    ppv.set_editor_property("unbound", True)
    s = ppv.settings
    for prop, value in POST.items():
        s.set_editor_property("override_" + prop, True)
        s.set_editor_property(prop, value)
    ppv.set_editor_property("settings", s)

    place(meshes("forest_terrain")[0], (0, 0, 0), label="Terrain", folder="Ground", materials={0: mats["ground"]})
    director(mats)
    # The game mode's default pawn has a visible ball; the start is out of every shot.
    spawn(unreal.PlayerStart, (0, 0, -20000), label="PlayerStart_OutOfView", folder="Gameplay")
    log(f"actors per folder {COUNTS}")
    if not les.save_current_level():
        raise RuntimeError("save_current_level failed")
    log(f"map saved: {MAP}")


# --- Scene data (tuned by looking at preview renders) -----------------------------------------------------------------------
HDRI = "kloofendal_misty_morning_puresky/kloofendal_misty_morning_puresky_4k"
SKY_YAW = -23.4                # turns the photographed sky so that its bright side (at -47 degrees in the file) is where the sun stands
SKY_INTENSITY = 1.1
SKYLIGHT_INTENSITY = 1.15
SUN_ELEVATION = 17.0
SUN_AZIMUTH = -24.0            # where the sun stands, seen from the trail: ahead (+X) and to the left (-Y)
SUN_LUX = 11.0
SUN_KELVIN = 4700.0
SUN_FOG = 1.25
FOG_DENSITY = 0.020
FOG_FALLOFF = 0.09
FOG_COLOR = (0.13, 0.20, 0.25)
FOG_SUN_COLOR = (0.42, 0.32, 0.20)
FOG_MAX_OPACITY = 0.97
VOL_EXTINCTION = 0.85
POINT_GLOW = 2.0
LAMP_GLOW = 4.5
LAMP_CANDELA = 9.0
HIKER_COLOR = (0.09, 0.15, 0.22)
FOREST = {"tall": 620, "medium": 420, "boulders": 110, "small": 900, "ferns": 5200, "rocks": 420, "stumps": 45, "logs": 40, "twigs": 1500, "grass": 5200}
LIVE = {"live_from": unreal.Vector(-6900.0, -170.0, 620.0), "live_to": unreal.Vector(-4700.0, -230.0, 560.0),
        "live_look": unreal.Vector(-600.0, 0.0, 60.0)}
POST = {
    "dynamic_global_illumination_method": unreal.DynamicGlobalIlluminationMethod.LUMEN,
    "reflection_method": unreal.ReflectionMethod.LUMEN,
    "auto_exposure_method": unreal.AutoExposureMethod.AEM_MANUAL,
    "auto_exposure_apply_physical_camera_exposure": False,
    "auto_exposure_bias": -0.35,
    "color_saturation": unreal.Vector4(1.05, 1.05, 1.05, 1.0),
    "color_contrast": unreal.Vector4(1.13, 1.13, 1.13, 1.0),
    "bloom_intensity": 0.65,
    "vignette_intensity": 0.35,
    "film_grain_intensity": 0.05,
    "scene_fringe_intensity": 0.1,
    "lumen_final_gather_quality": 2.0,
    "lumen_reflection_quality": 1.0,
    "lumen_scene_lighting_quality": 1.0,
}


def main():
    unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous(["/Game"], True)
    needles = (0.95, 1.0, 0.80)
    dress_model("fir_tree_01", alpha={"fir_tree_01_twig": "fir_tree_01_twig_alpha_2k"}, tint=needles, glow=0.55, bend=2.2e-6, flutter=0.9)
    dress_model("fir_sapling_medium", alpha={"fir_sapling_medium_twigs": "fir_sapling_medium_twigs_alpha_2k"}, tint=needles, glow=0.6, bend=5.0e-6, flutter=0.8)
    dress_model("fir_sapling", alpha={"fir_sapling_twigs": "fir_sapling_twigs_alpha_2k"}, tint=(1.05, 1.1, 0.8), glow=0.7, bend=1.2e-4, flutter=0.4)
    dress_model("fern_02", alpha={"fern_02": "fern_02_alpha_2k"}, tint=(1.15, 1.2, 0.75), glow=0.9, bend=4.0e-4, flutter=0.7)
    dress_model("grass_medium_01", alpha={"grass_medium_01": "grass_medium_01_alpha_2k"}, tint=(1.1, 1.1, 0.75), glow=0.8, bend=2.0e-3, flutter=0.5)
    dress_model("rock_moss_set_01", moss=1.0, tint=(0.62, 0.62, 0.60))
    dress_model("rock_moss_set_02", moss=1.0, tint=(0.66, 0.66, 0.64))
    for stump in ("tree_stump_01", "tree_stump_02"):
        dress_model(stump, moss=0.8, tint=(0.80, 0.76, 0.72))
    dress_model("dead_tree_trunk", moss=0.85, tint=(0.75, 0.72, 0.70))
    dress_model("dry_branches_medium_01", tint=(0.8, 0.76, 0.72))
    mats = {"sky": make_sky(), "ground": make_ground(), "points": make_points(), "lamp": make_lamp(), "post": make_wood(), "hiker": make_hiker()}
    build_map(mats)


main()
