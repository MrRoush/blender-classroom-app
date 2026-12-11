"""Run with Blender in background mode to exercise the real Blender API."""

import os
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy


ROOT = Path(__file__).resolve().parents[1]
package = os.environ.get("CLASSROOM_TEST_ZIP")
if package:
    assert bpy.ops.preferences.addon_install(filepath=package, overwrite=True) == {"FINISHED"}
else:
    sys.path.insert(0, str(ROOT))
addon = addon_utils.enable("classroom_addon", default_set=True)
assert addon is not None
assert bpy.app.timers.is_registered(addon.autosave_wip)

with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    template = root / "Project" / "Template"
    template.mkdir(parents=True)
    texture = template / "texture.ppm"
    texture.write_bytes(b"P6\n1 1\n255\n\xff\x00\x00")
    image = bpy.data.images.load(str(texture))
    image.use_fake_user = True
    bpy.ops.wm.save_as_mainfile(filepath=str(template / "starter.blend"))
    image.filepath = "//texture.ppm"
    bpy.ops.wm.save_mainfile()

    prefs = bpy.context.preferences.addons["classroom_addon"].preferences
    assert prefs.view == "STUDENT"
    prefs.view = "TEACHER"
    assert addon._view_save_error == ""
    prefs.view = "STUDENT"
    prefs.server_folder = str(root)
    prefs.student = "Student"
    prefs.project = "Project"
    session = bpy.context.window_manager.classroom_session
    session.new_code = session.confirm_code = "teacher code"
    assert bpy.ops.classroom.setup() == {"FINISHED"}
    assert session.new_code == ""

    assert bpy.ops.classroom.open_project() == {"FINISHED"}
    work = root / "Project" / "WIP" / "Student.blend"
    assert Path(bpy.data.filepath) == work
    assert work.exists()
    renders = root / "Project" / "Renders" / "Student"
    scene = bpy.context.scene
    assert Path(bpy.path.abspath(scene.render.filepath)).resolve() == renders
    camera = bpy.data.objects.new("Render camera", bpy.data.cameras.new("Render camera"))
    scene.collection.objects.link(camera)
    camera.location = (0, 0, 10)
    scene.camera = camera
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 1
    scene.render.resolution_x = scene.render.resolution_y = 8
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.frame_start, scene.frame_end = 1, 2
    assert bpy.ops.render.render(animation=True) == {"FINISHED"}
    assert (renders / "0001.png").is_file()
    assert (renders / "0002.png").is_file()
    assert Path(bpy.path.abspath(bpy.data.images["texture.ppm"].filepath)).resolve() == texture
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("Student work", None))
    assert bpy.data.is_dirty
    assert addon.autosave_wip() == 300.0
    assert addon._autosave_error == ""
    addon.open_blend(work)
    assert addon._active_work_path is None
    assert "Student work" in bpy.data.objects
    assert bpy.ops.classroom.save_wip() == {"FINISHED"}
    assert bpy.ops.classroom.submit() == {"FINISHED"}
    submission = root / "Project" / "Student Submissions" / "Student.blend"
    assert submission.exists()
    assert not work.exists()
    assert Path(bpy.data.filepath) == submission
    assert Path(bpy.path.abspath(bpy.context.scene.render.filepath)).resolve() == renders
    assert "Student work" in bpy.data.objects
    assert Path(bpy.path.abspath(bpy.data.images["texture.ppm"].filepath)).resolve() == texture
    assert bpy.ops.classroom.lock() == {"FINISHED"}
    session = bpy.context.window_manager.classroom_session
    session.code = "teacher code"
    assert bpy.ops.classroom.unlock() == {"FINISHED"}
    prefs.file_category = "Student Submissions"
    prefs.selected_file = "Student.blend"
    assert bpy.ops.classroom.open_file() == {"FINISHED"}

addon_utils.disable("classroom_addon", default_set=True)
assert not bpy.app.timers.is_registered(addon.autosave_wip)
print("Blender classroom integration passed")
