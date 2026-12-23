"""Cameras, Level Sequences and Movie Render Queue presets for the Showcase map (media only).

Runs inside the editor (UE 5.8.4 Python) through the queue, after ue_build_scene.py:
    Tools/showcase/ue_python.bat Tools/showcase/ue_build_sequences.py
Reads Tools/showcase/shots.json. Every camera is a CineCameraActor with a location and a look-at point (keys over time for
a move). Every still and shot has a cue, keyed on the map's ANRShowcaseDirector:
  "time"      schedule time of the first frame shown (s): cell k is created at k x "interval", nearest pair first;
  "interval"  seconds between two cells;
  "after"     true: NavReady (NR); false: the uncoordinated baseline B0;
  "marks"     how strongly the painted points show (0 = none: the forest without its explanation);
  "hiker"     where the walking figure is on the trail (X) at the first frame; left out: nobody.
The forest starts again at every cue. Cells due before the first frame shown are created during the preset's warm-up
frames, so the shot begins with the forest the schedule asks for.
  "stills": groups of cameras -> one SEQ_Stills_<group> each (2 frames per camera; every camera cut gets its own warm-up).
  "shots":  camera moves -> one SEQ_<name> each, 30 frames per second.
Writes the presets CFG_Preview, CFG_Final (2560x1440, 8 temporal samples), CFG_Still (4K, 16 samples) and
CFG_StillPreview to /Game/Showcase/Cinematics. Output goes to <project>/Saved/MovieRenders/<sequence>/.
Adapted from UE5-SquadQuery's Showcase pipeline.
"""
import json
import math
import os

import unreal

MAP = "/Game/Showcase/Maps/Showcase"
CINE = "/Game/Showcase/Cinematics"
PROJECT = os.path.normpath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
SHOTS = os.path.join(PROJECT, "..", "Tools", "showcase", "shots.json")
assets = unreal.EditorAssetLibrary
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
tools = unreal.AssetToolsHelpers.get_asset_tools()

FPS = 30
WARMUP = 64          # frames before the first one shown, in every preset: a preview shows the same moments as the final


def log(msg):
    unreal.log("SHOWCASE_SEQ " + msg)


def look_rotation(loc, look):
    dx, dy, dz = (look[i] - loc[i] for i in range(3))
    yaw = math.degrees(math.atan2(dy, dx))
    pitch = math.degrees(math.atan2(dz, math.hypot(dx, dy)))
    return pitch, yaw


def make_camera(name, focal, fstop, focus):
    cam = actors.spawn_actor_from_class(unreal.CineCameraActor, unreal.Vector(0, 0, 0))
    cam.set_actor_label(name)
    cam.set_folder_path("Cameras")
    comp = cam.get_cine_camera_component()
    comp.set_editor_property("current_focal_length", float(focal))
    comp.set_editor_property("current_aperture", float(fstop))
    fs = comp.get_editor_property("focus_settings")
    fs.set_editor_property("focus_method", unreal.CameraFocusMethod.MANUAL)
    fs.set_editor_property("manual_focus_distance", float(focus))
    comp.set_editor_property("focus_settings", fs)
    return cam


def find_director():
    found = [a for a in actors.get_all_level_actors() if isinstance(a, unreal.NRShowcaseDirector)]
    if len(found) != 1:
        raise RuntimeError(f"expected one NRShowcaseDirector in {MAP}, found {len(found)}")
    return found[0]


def new_sequence(name, frames, fps):
    path = f"{CINE}/{name}"
    if assets.does_asset_exist(path):
        assets.delete_asset(path)
    seq = tools.create_asset(name, CINE, unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
    seq.set_display_rate(unreal.FrameRate(fps, 1))
    seq.set_playback_start(0)
    seq.set_playback_end(frames)
    return seq


def add_camera_cut(seq, binding, start, end):
    tracks = seq.find_tracks_by_type(unreal.MovieSceneCameraCutTrack)
    track = tracks[0] if tracks else seq.add_track(unreal.MovieSceneCameraCutTrack)
    section = track.add_section()
    section.set_range(start, end)
    section.set_camera_binding_id(seq.get_binding_id(binding))


def key_transform(seq, binding, keys, fps, start=0):
    """keys: [(frame, loc, (pitch, yaw))]. Auto (smooth) tangents: two keys give an ease-in/ease-out move."""
    track = binding.add_track(unreal.MovieScene3DTransformTrack)
    section = track.add_section()
    # Through the frame after the last key: a still's 2 frames both lie inside its section (outside it the camera
    # would fall back to where it stands in the map, the origin).
    section.set_range(start, start + max(k[0] for k in keys) + 2)
    ch = section.get_all_channels()      # location X Y Z, rotation X(roll) Y(pitch) Z(yaw), scale X Y Z
    prev_yaw = None
    for frame, loc, (pitch, yaw) in keys:
        if prev_yaw is not None:          # unwrap, so a key pair never spins the long way round
            while yaw - prev_yaw > 180.0:
                yaw -= 360.0
            while yaw - prev_yaw < -180.0:
                yaw += 360.0
        prev_yaw = yaw
        t = unreal.FrameNumber(start + frame)
        for i in range(3):
            ch[i].add_key(t, float(loc[i]))
        ch[3].add_key(t, 0.0)
        ch[4].add_key(t, float(pitch))
        ch[5].add_key(t, float(yaw))
        for i in range(6, 9):
            ch[i].add_key(t, 1.0)


def key_cues(seq, director, cues, frames):
    """cues: [(frame, serial, cue)]: the director's Interp properties, held until the next cue."""
    binding = seq.add_possessable(director)
    tracks = {"CueSerial": unreal.MovieSceneIntegerTrack, "CueTime": unreal.MovieSceneFloatTrack,
              "WarmupSeconds": unreal.MovieSceneFloatTrack, "bNavReady": unreal.MovieSceneBoolTrack,
              "CellInterval": unreal.MovieSceneFloatTrack, "HikerX": unreal.MovieSceneFloatTrack, "MarkingStrength": unreal.MovieSceneFloatTrack}
    channels = {}
    for name, cls in tracks.items():
        track = binding.add_track(cls)
        track.set_property_name_and_path(name, name)
        section = track.add_section()
        section.set_range(0, frames)
        channels[name] = section.get_all_channels()[0]
    hold = {"interpolation": unreal.MovieSceneKeyInterpolation.CONSTANT}
    for frame, serial, cue in cues:
        t = unreal.FrameNumber(frame)
        channels["CueSerial"].add_key(t, serial)
        channels["CueTime"].add_key(t, float(cue["time"]), **hold)
        channels["WarmupSeconds"].add_key(t, WARMUP / FPS, **hold)
        channels["bNavReady"].add_key(t, bool(cue["after"]))
        channels["CellInterval"].add_key(t, float(cue.get("interval", 1.4)), **hold)
        channels["HikerX"].add_key(t, float(cue.get("hiker", 1.0e6)), **hold)
        channels["MarkingStrength"].add_key(t, float(cue["marks"]), **hold)


def make_config(name, width, height, spatial, temporal):
    path = f"{CINE}/{name}"
    if assets.does_asset_exist(path):
        assets.delete_asset(path)
    cfg = tools.create_asset(name, CINE, unreal.MoviePipelinePrimaryConfig, unreal.MoviePipelinePrimaryConfigFactory())
    out = cfg.find_or_add_setting_by_class(unreal.MoviePipelineOutputSetting)
    out.set_editor_property("output_directory", unreal.DirectoryPath(os.path.join(PROJECT, "Saved", "MovieRenders").replace("\\", "/")))
    out.set_editor_property("output_resolution", unreal.IntPoint(width, height))
    out.set_editor_property("file_name_format", "{sequence_name}/{shot_name}.{frame_number}")
    out.set_editor_property("zero_pad_frame_numbers", 4)
    out.set_editor_property("override_existing_output", True)
    cfg.find_or_add_setting_by_class(unreal.MoviePipelineDeferredPassBase)
    cfg.find_or_add_setting_by_class(unreal.MoviePipelineImageSequenceOutput_PNG)
    aa = cfg.find_or_add_setting_by_class(unreal.MoviePipelineAntiAliasingSetting)
    aa.set_editor_property("spatial_sample_count", spatial)
    aa.set_editor_property("temporal_sample_count", temporal)
    aa.set_editor_property("engine_warm_up_count", WARMUP)
    aa.set_editor_property("render_warm_up_frames", True)
    aa.set_editor_property("use_camera_cut_for_warm_up", False)
    go = cfg.find_or_add_setting_by_class(unreal.MoviePipelineGameOverrideSetting)
    go.set_editor_property("cinematic_quality_settings", True)
    # Keep texture streaming on (the setting's default loads every texture in full, which overflowed the 8 GB GPU at 4K in
    # an earlier showcase). The pool size is set in run_mrq.py.
    go.set_editor_property("texture_streaming", unreal.MoviePipelineTextureStreamingMethod.NONE)
    assets.save_loaded_asset(cfg)


def build_stills(name, stills, director):
    seq = new_sequence(name, 2 * len(stills), FPS)
    for i, s in enumerate(stills):
        cam = make_camera("CAM_" + s["name"], s["focal"], s["fstop"], s["focus"])
        binding = seq.add_possessable(cam)
        key_transform(seq, binding, [(0, s["loc"], look_rotation(s["loc"], s["look"]))], FPS, start=2 * i)
        add_camera_cut(seq, binding, 2 * i, 2 * i + 2)
    key_cues(seq, director, [(2 * i, i + 1, s["cue"]) for i, s in enumerate(stills)], 2 * len(stills))
    assets.save_loaded_asset(seq)
    log(f"{name}: {len(stills)} stills")


def build_shot(s, director):
    frames = int(round(s["seconds"] * FPS))
    seq = new_sequence("SEQ_" + s["name"], frames, FPS)
    cam = make_camera("CAM_" + s["name"], s["focal"], s["fstop"], s["focus"])
    binding = seq.add_possessable(cam)
    keys = [(int(round(k["t"] * FPS)), k["loc"], look_rotation(k["loc"], k["look"])) for k in s["keys"]]
    key_transform(seq, binding, keys, FPS)
    add_camera_cut(seq, binding, 0, frames)
    key_cues(seq, director, [(0, 1, s["cue"])], frames)
    assets.save_loaded_asset(seq)
    log(f"SEQ_{s['name']}: {frames} frames")


def main():
    unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous(["/Game"], True)
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if not les.load_level(MAP):
        raise RuntimeError("load_level failed")
    for a in actors.get_all_level_actors():
        if str(a.get_folder_path()) == "Cameras":
            actors.destroy_actor(a)
    director = find_director()

    data = json.load(open(SHOTS, encoding="utf-8"))
    for group in data["stills"]:
        build_stills("SEQ_Stills_" + group["name"], group["cams"], director)
    for s in data["shots"]:
        build_shot(s, director)

    make_config("CFG_Look", 1280, 720, 1, 1)
    make_config("CFG_Preview", 1920, 1080, 1, 2)
    make_config("CFG_Final", 2560, 1440, 1, 8)
    make_config("CFG_Still", 3840, 2160, 16, 1)
    make_config("CFG_StillPreview", 1920, 1080, 4, 1)
    if not les.save_current_level():
        raise RuntimeError("save_current_level failed")
    log("done")


main()
