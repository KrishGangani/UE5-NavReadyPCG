"""Import the Showcase art (NavReadyPCG/ArtSource, fetched by Tools/fetch_assets.py) into /Game/Showcase/Art.

Runs inside the editor (UE 5.8.4 Python), through the queue, after make_terrain.py:
    Tools/showcase/ue_python.bat Tools/showcase/ue_import_assets.py

- glTF models go through Interchange with copies of Epic's default glTF pipeline stack (BaseEngine.ini,
  ContentImportSettings): Nanite on, every mesh a static mesh, and, except for the terrain, no distance field (DistanceFieldResolutionScale 0: a
  field of a million thin leaves costs minutes and memory and only darkens the lighting).
  * SINGLE objects (the stumps, the trunk, the terrain) combine their parts into one static mesh.
  * Every other model is a set of variants: each keeps its own mesh and its own origin (bake_meshes off).
- The tall fir's file holds 19 million vertices' worth of trees; only the two lighter ones (SUBSET) are imported, from a
  copy that contains just their data (<name>_part.gltf, next to the original). The downloaded files are never changed.
- Textures are imported on their own, straight from the files: colour maps as sRGB, normal maps as TC_NORMALMAP (Poly
  Haven's nor_gl is OpenGL green, so green is flipped), AO/roughness/metal and roughness maps linear, and the leaves' real
  cut-out masks (the extra PNGs, "maps" in assets_manifest.json) as linear masks. The scene script builds every material.
- What blocks a walker gets simple collision here, because PCG spawns it with a blocking profile and navigation reads the
  simple shapes: a box around the trunk for the firs, a box for the fallen trunk, three crossed boxes (an octagon-like footprint) for rocks and stumps.
  Ferns, grass and knee-high saplings get none, so they don't block navigation.
- The HDRI imports as a long-lat cube map (the texture pipeline's default), used by the sky dome.
Writes Saved/showcase_import_report.json: every static mesh with its bounds, slots and collision.
Adapted from UE5-SquadQuery's Showcase pipeline.
"""
import glob
import json
import os

import unreal

PROJECT = os.path.normpath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
ART = os.path.join(PROJECT, "ArtSource")
DEST = "/Game/Showcase/Art"
PIPE_COMBINED = "/Game/Showcase/Import/PL_ShowcaseGLTFCombined"
PIPE_TERRAIN = "/Game/Showcase/Import/PL_ShowcaseGLTFTerrain"
PIPE_SEPARATE = "/Game/Showcase/Import/PL_ShowcaseGLTFSeparate"
GLTF_PIPE = "/Interchange/Pipelines/DefaultGLTFPipeline.DefaultGLTFPipeline"
TEXTURE_SETS = {"forest_ground_04", "forest_leaves_04", "brown_planks_05"}
SINGLE = {"tree_stump_01", "tree_stump_02", "dead_tree_trunk", "forest_terrain"}
SUBSET = {"fir_tree_01": ("_b_", "_c_")}
FOLIAGE = ("fir_", "fern_", "grass_")
# Trunk boxes in cm: (part of the mesh name, width, height).
TRUNKS = (("fir_tree_01", 52.0, 500.0), ("fir_sapling_medium", 30.0, 400.0))
ROUNDED = ("rock_moss_set", "tree_stump")

assets = unreal.EditorAssetLibrary
manager = unreal.InterchangeManager.get_interchange_manager_scripted()


def log(msg):
    unreal.log("SHOWCASE_IMPORT " + msg)


def pipeline_copy(path: str, combine, bake: bool, distance_field: float = 0.0) -> str:
    if assets.does_asset_exist(path):
        assets.delete_asset(path)
    source = unreal.load_asset("/Interchange/Pipelines/DefaultGLTFAssetsPipeline.DefaultGLTFAssetsPipeline")
    assets.duplicate_loaded_asset(source, path)
    pipe = unreal.load_asset(path)
    mesh = pipe.get_editor_property("mesh_pipeline")
    mesh.set_editor_property("combine_static_meshes_behavior", combine)
    mesh.set_editor_property("build_nanite", True)
    mesh.set_editor_property("collision", False)   # bCollision: no collision shapes
    mesh.set_editor_property("distance_field_resolution_scale", distance_field)
    common = pipe.get_editor_property("common_meshes_properties")
    common.set_editor_property("force_all_mesh_as_type", unreal.InterchangeForceMeshType.IFMT_STATIC_MESH)
    common.set_editor_property("bake_meshes", bake)
    assets.save_asset(path, only_if_is_dirty=False)
    return pipe.get_path_name()


def subset_copy(gltf: str, keep) -> str:
    """A copy of a .gltf with only the nodes whose name contains one of `keep`, and only their vertex data."""
    data = json.load(open(gltf, encoding="utf-8"))
    folder = os.path.dirname(gltf)
    nodes = [n for n in data["nodes"] if "mesh" in n and any(k in n["name"] for k in keep)]
    meshes = [data["meshes"][n["mesh"]] for n in nodes]
    accessors, views, chunks, offset, done = [], [], [], 0, {}
    source = open(os.path.join(folder, data["buffers"][0]["uri"]), "rb")

    def take(index):
        nonlocal offset
        if index in done:
            return done[index]
        accessor = dict(data["accessors"][index])
        view = dict(data["bufferViews"][accessor["bufferView"]])
        source.seek(view.get("byteOffset", 0))
        blob = source.read(view["byteLength"])
        blob += b"\0" * (-len(blob) % 4)
        view["byteOffset"] = offset
        view["buffer"] = 0
        offset += len(blob)
        chunks.append(blob)
        views.append(view)
        accessor["bufferView"] = len(views) - 1
        accessors.append(accessor)
        done[index] = len(accessors) - 1
        return done[index]

    for mesh in meshes:
        for prim in mesh["primitives"]:
            prim["attributes"] = {k: take(v) for k, v in prim["attributes"].items()}
            prim["indices"] = take(prim["indices"])
    source.close()
    for i, node in enumerate(nodes):
        node["mesh"] = i
        node.pop("children", None)
    stem = gltf[:-5] + "_part"
    with open(stem + ".bin", "wb") as f:
        for blob in chunks:
            f.write(blob)
    data.update(nodes=nodes, meshes=meshes, accessors=accessors, bufferViews=views, scenes=[{"nodes": list(range(len(nodes)))}], scene=0,
                buffers=[{"uri": os.path.basename(stem) + ".bin", "byteLength": offset}])
    with open(stem + ".gltf", "w", encoding="utf-8") as f:
        json.dump(data, f)
    return stem + ".gltf"


def import_file(path: str, content_path: str, pipelines=None) -> None:
    params = unreal.ImportAssetParameters()
    params.is_automated = True
    params.replace_existing = True
    if pipelines:
        params.override_pipelines = [unreal.SoftObjectPath(p) for p in pipelines]
    source = manager.create_source_data(path)
    ok = manager.import_asset(content_path, source, params)
    log(f"{'ok  ' if ok else 'FAIL'} {os.path.basename(path)} -> {content_path}")


def set_texture(path: str) -> None:
    name = path.rsplit("/", 1)[-1].split(".")[0].lower()
    tex = unreal.load_asset(path)
    if not isinstance(tex, unreal.Texture2D):
        return
    if "_nor_gl" in name:
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property("flip_green_channel", True)
        tex.set_editor_property("srgb", False)
    elif "_alpha" in name:
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
        # Keeps leaves from thinning out in the smaller mips: the share of texels above the cut-off stays the same.
        tex.set_editor_property("alpha_coverage_thresholds", unreal.Vector4(0.5, 0.0, 0.0, 0.0))
        tex.set_editor_property("do_scale_mips_for_alpha_coverage", True)
        tex.set_editor_property("srgb", False)
    elif "_arm" in name or "_rough" in name:
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
        tex.set_editor_property("srgb", False)
    assets.save_asset(path, only_if_is_dirty=False)


def set_collision(mesh, box) -> str:
    """Boxes only: the static mesh editor's hull tools need an open editor, and navigation only reads the footprint."""
    path = mesh.get_path_name().lower()          # the folder is the model's name; the mesh's own name often says nothing
    body = mesh.get_editor_property("body_setup")
    size, centre = box.max - box.min, (box.max + box.min) * 0.5
    boxes = [((w, w, h), (0.0, 0.0, 0.5 * h)) for stem, w, h in TRUNKS if f"/{stem}/" in path]
    if "/dead_tree_trunk/" in path:
        boxes = [((size.x, 0.75 * size.y, 0.8 * size.z), (centre.x, centre.y, centre.z))]
    elif any(h in path for h in ROUNDED):
        boxes = [((a * size.x, b * size.y, 0.85 * size.z), (centre.x, centre.y, centre.z)) for a, b in ((0.86, 0.42), (0.42, 0.86), (0.68, 0.68))]
    if not boxes:
        return "none"
    shapes = []
    for (x, y, z), at in boxes:
        shape = unreal.KBoxElem()
        for prop, value in (("x", x), ("y", y), ("z", z), ("center", unreal.Vector(*at))):
            shape.set_editor_property(prop, value)
        shapes.append(shape)
    geometry = unreal.KAggregateGeom()
    geometry.set_editor_property("box_elems", shapes)
    body.set_editor_property("agg_geom", geometry)
    body.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_DEFAULT)
    return f"{len(shapes)} box"


def main():
    # A commandlet doesn't scan the asset registry up front; scan the folders this script reads or lists.
    unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous(["/Game", "/Interchange"], True)
    combined = pipeline_copy(PIPE_COMBINED, unreal.InterchangeCombineStaticMeshesBehavior.ALL, True)
    separate = pipeline_copy(PIPE_SEPARATE, unreal.InterchangeCombineStaticMeshesBehavior.DO_NOT_COMBINE, False)
    # Lumen's software tracing sees the ground through its distance field.
    terrain = pipeline_copy(PIPE_TERRAIN, unreal.InterchangeCombineStaticMeshesBehavior.ALL, True, 1.0)
    for gltf in sorted(glob.glob(os.path.join(ART, "polyhaven", "*", "*k.gltf")) + glob.glob(os.path.join(ART, "generated", "*", "*.gltf"))):
        folder = os.path.dirname(gltf)
        asset_id = os.path.basename(folder)
        dest = f"{DEST}/{asset_id}"
        for texture in sorted(glob.glob(os.path.join(folder, "textures", "*.*"))):
            if not assets.does_asset_exist(f"{dest}/Maps/{os.path.splitext(os.path.basename(texture))[0]}"):
                import_file(texture, f"{dest}/Maps")
        if asset_id not in TEXTURE_SETS and not assets.does_directory_have_assets(f"{dest}/Mesh", True):
            source = subset_copy(gltf, SUBSET[asset_id]) if asset_id in SUBSET else gltf
            pipe = terrain if asset_id == "forest_terrain" else combined if asset_id in SINGLE else separate
            import_file(source, f"{dest}/Mesh", [pipe, GLTF_PIPE])
    for hdr in sorted(glob.glob(os.path.join(ART, "polyhaven", "*", "*.hdr"))):
        import_file(hdr, f"{DEST}/{os.path.basename(os.path.dirname(hdr))}")
    manager.wait_until_all_tasks_done(False)

    for path in assets.list_assets(DEST, recursive=True, include_folder=False):
        if "/Maps/" in path:
            set_texture(path)

    report = {}
    for path in assets.list_assets(DEST, recursive=True, include_folder=False):
        obj = unreal.load_asset(path)
        if not isinstance(obj, unreal.StaticMesh):
            continue
        box = obj.get_bounding_box()
        nanite = obj.get_editor_property("nanite_settings")
        if any(f"/{stem}" in path.lower() for stem in FOLIAGE) and nanite.shape_preservation != unreal.NaniteShapePreservation.PRESERVE_AREA:
            # Thin leaves: distant clusters keep the crown's area, not its triangles.
            nanite.set_editor_property("shape_preservation", unreal.NaniteShapePreservation.PRESERVE_AREA)
            obj.set_editor_property("nanite_settings", nanite)
        kind = set_collision(obj, box)
        assets.save_loaded_asset(obj, only_if_is_dirty=False)
        report[obj.get_path_name()] = {
            "min": [round(v, 1) for v in (box.min.x, box.min.y, box.min.z)], "max": [round(v, 1) for v in (box.max.x, box.max.y, box.max.z)],
            "slots": [str(m.material_slot_name) for m in obj.get_editor_property("static_materials")],
            "nanite": obj.get_editor_property("nanite_settings").enabled, "collision": kind}
    assets.save_directory(DEST, only_if_is_dirty=False, recursive=True)      # an imported asset lives only in memory until it is saved
    out = os.path.join(PROJECT, "Saved", "showcase_import_report.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    log(f"report -> {out} ({len(report)} meshes)")


main()
