"""Cycles setup and vertical field of view shared by the places."""

import os
import time
from math import radians

import bpy


def settings(gpu, exposure, look):
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.render.threads_mode = "FIXED"
    s.render.threads = 4
    s.cycles.use_adaptive_sampling = True
    s.cycles.adaptive_threshold = 0.035
    s.cycles.use_denoising = True
    s.cycles.max_bounces = 8
    s.cycles.sample_clamp_direct = 110.0
    s.cycles.diffuse_bounces = 4
    if gpu:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.refresh_devices()
        for device in prefs.devices:
            device.use = device.type == "METAL"
        s.cycles.device = "GPU"
    s.render.resolution_percentage = 100
    s.render.image_settings.file_format = "PNG"
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = look
    s.view_settings.exposure = exposure
    return s


def shoot(s, path, width, samples, eye, aim, fov):
    cam = s.camera
    cam.location = eye
    cam.rotation_euler = aim.to_track_quat("-Z", "Y").to_euler()
    cam.data.sensor_fit = "VERTICAL"
    cam.data.angle = radians(fov)
    s.render.resolution_x = width
    s.render.resolution_y = round(width * 9 / 16)
    s.cycles.samples = samples
    s.render.filepath = str(path)
    t = time.monotonic()
    bpy.ops.render.render(write_still=True)
    if os.environ.get("RPG_SAVE_EXR") == "1":
        # Read the same samples before the display transform. Leave the PNG
        # settings intact for the next shot, including after a failed write.
        image = s.render.image_settings
        previous = image.file_format, image.color_depth
        try:
            image.file_format = "OPEN_EXR"
            image.color_depth = "32"
            bpy.data.images["Render Result"].save_render(str(path.with_suffix(".exr")), scene=s)
        finally:
            image.file_format, image.color_depth = previous
    print(
        "Cycles",
        path.name,
        width,
        s.render.resolution_y,
        samples,
        s.cycles.device,
        round(time.monotonic() - t, 2),
        "s",
        flush=True,
    )
