import importlib
import os
from pathlib import Path
import stat
import sys
import tempfile
import types
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def fake_blender():
    bpy = types.ModuleType("bpy")
    bpy.__path__ = []
    props = types.ModuleType("bpy.props")
    for name in ("EnumProperty", "PointerProperty", "StringProperty"):
        setattr(props, name, lambda **kwargs: None)
    blender_types = types.ModuleType("bpy.types")
    for name in ("AddonPreferences", "Operator", "Panel", "PropertyGroup"):
        setattr(blender_types, name, type(name, (), {}))
    bpy.data = types.SimpleNamespace(filepath="", is_dirty=False, scenes=[])
    bpy.context = types.SimpleNamespace(window_manager=types.SimpleNamespace(windows=[]))

    def open_mainfile(filepath, **kwargs):
        if not Path(filepath).is_file():
            return {"CANCELLED"}
        bpy.data.filepath = filepath
        return {"FINISHED"}

    def save_as_mainfile(filepath, **kwargs):
        Path(filepath).write_bytes(Path(bpy.data.filepath).read_bytes())
        return {"FINISHED"}

    bpy.ops = types.SimpleNamespace(wm=types.SimpleNamespace(
        open_mainfile=open_mainfile,
        save_as_mainfile=save_as_mainfile,
        save_mainfile=lambda: {"FINISHED"},
        save_userpref=lambda: {"FINISHED"},
    ))
    app = types.ModuleType("bpy.app")
    handlers = types.ModuleType("bpy.app.handlers")
    handlers.persistent = lambda function: function
    app.handlers = handlers
    bpy.app = app
    return {"bpy": bpy, "bpy.props": props, "bpy.types": blender_types,
            "bpy.app": app, "bpy.app.handlers": handlers}


class ClassroomTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = patch.dict(sys.modules, fake_blender())
        cls.modules.start()
        cls.addon = importlib.import_module("classroom_addon")
        cls.core = cls.addon.core
        cls.bpy = sys.modules["bpy"]

    @classmethod
    def tearDownClass(cls):
        cls.modules.stop()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.folder = self.root / "Project 1"
        template = self.folder / "Template"
        template.mkdir(parents=True)
        (template / "starter.blend").write_bytes(b"template")
        self.prefs = types.SimpleNamespace(
            server_folder=str(self.root), student="Student One", project="Project 1",
            file_category="WIP", selected_file="Student One.blend", view="STUDENT",
        )
        self.session = types.SimpleNamespace(code="", new_code="", confirm_code="")
        self.context = types.SimpleNamespace(
            preferences=types.SimpleNamespace(addons={
                "classroom_addon": types.SimpleNamespace(preferences=self.prefs)
            }),
            window_manager=types.SimpleNamespace(classroom_session=self.session),
        )
        self.addon._teacher_root = None
        self.addon._active_work_path = None
        self.addon._autosave_error = ""
        self.addon._view_save_error = ""
        self.bpy.data.filepath = ""
        self.bpy.data.is_dirty = False
        self.bpy.data.scenes = [
            types.SimpleNamespace(library=None, render=types.SimpleNamespace(filepath="/tmp/")),
            types.SimpleNamespace(library="linked", render=types.SimpleNamespace(filepath="/tmp/")),
        ]

    def operator(self, cls):
        operator = cls()
        operator.report = lambda *args: None
        return operator

    def test_setup_unlock_and_change_code(self):
        self.session.new_code = self.session.confirm_code = "first code"
        self.operator(self.addon.CLASSROOM_OT_setup).run(self.context)
        self.assertEqual(self.session.new_code, "")
        self.assertTrue(self.core.verify_teacher_code(self.root, "first code"))
        with self.assertRaisesRegex(ValueError, "already configured"):
            self.core.initialize_teacher_code(self.root, "replacement")
        self.assertTrue(self.core.verify_teacher_code(self.root, "first code"))
        self.addon._teacher_root = None
        self.session.code = "wrong"
        with self.assertRaisesRegex(ValueError, "Incorrect"):
            self.operator(self.addon.CLASSROOM_OT_unlock).run(self.context)
        self.assertEqual(self.session.code, "")
        self.session.code = "first code"
        self.operator(self.addon.CLASSROOM_OT_unlock).run(self.context)
        self.session.code = "first code"
        self.session.new_code = self.session.confirm_code = "new code"
        self.operator(self.addon.CLASSROOM_OT_change_code).run(self.context)
        self.assertTrue(self.core.verify_teacher_code(self.root, "new code"))
        self.assertFalse(self.core.verify_teacher_code(self.root, "first code"))
        self.addon.server_folder_changed(self.prefs, self.context)
        self.assertFalse(self.addon.teacher_unlocked(self.context))

    def test_mismatched_codes_do_not_create_config(self):
        self.session.new_code, self.session.confirm_code = "a", "b"
        with self.assertRaisesRegex(ValueError, "do not match"):
            self.operator(self.addon.CLASSROOM_OT_setup).run(self.context)
        self.assertFalse((self.root / self.core.CONFIG_NAME).exists())
        self.assertEqual(self.session.confirm_code, "")

    @unittest.skipIf(os.name == "nt", "POSIX file modes are not available")
    def test_setup_configuration_is_readable_with_restrictive_umask(self):
        previous = os.umask(0o077)
        try:
            self.core.initialize_teacher_code(self.root, "teacher code")
        finally:
            os.umask(previous)
        mode = stat.S_IMODE((self.root / self.core.CONFIG_NAME).stat().st_mode)
        self.assertEqual(mode, 0o644)

    def test_open_save_and_submit_without_overwriting(self):
        self.operator(self.addon.CLASSROOM_OT_open_project).run(self.context)
        work = self.folder / "WIP" / "Student One.blend"
        self.assertEqual(work.read_bytes(), b"template")
        self.assertEqual(Path(self.bpy.data.filepath), work)
        work.write_bytes(b"student work")
        self.operator(self.addon.CLASSROOM_OT_save_wip).run(self.context)
        submission = self.folder / "Student Submissions" / "Student One.blend"
        submission.parent.mkdir()
        submission.write_bytes(b"existing submission")
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.operator(self.addon.CLASSROOM_OT_submit).run(self.context)
        self.assertEqual(submission.read_bytes(), b"existing submission")
        self.assertTrue(work.exists())
        submission.unlink()
        self.operator(self.addon.CLASSROOM_OT_submit).run(self.context)
        self.assertEqual(submission.read_bytes(), b"student work")
        self.assertFalse(work.exists())
        self.assertEqual(Path(self.bpy.data.filepath), submission)

    def test_cannot_submit_another_students_open_file(self):
        self.operator(self.addon.CLASSROOM_OT_open_project).run(self.context)
        self.prefs.student = "Another Student"
        with self.assertRaisesRegex(ValueError, "Open your project first"):
            self.operator(self.addon.CLASSROOM_OT_submit).run(self.context)

    def test_open_project_sets_render_folder_for_local_scenes(self):
        self.operator(self.addon.CLASSROOM_OT_open_project).run(self.context)
        renders = self.folder / "Renders" / "Student One"
        self.assertTrue(renders.is_dir())
        local, linked = self.bpy.data.scenes
        self.assertEqual(local.render.filepath, "//../Renders/Student One/")
        self.assertEqual(linked.render.filepath, "/tmp/")
        local.render.filepath = "/tmp/changed"
        self.operator(self.addon.CLASSROOM_OT_open_project).run(self.context)
        self.assertEqual(local.render.filepath, "//../Renders/Student One/")
        self.prefs.student = "Student Two"
        self.operator(self.addon.CLASSROOM_OT_open_project).run(self.context)
        self.assertTrue((self.folder / "Renders" / "Student Two").is_dir())
        self.assertEqual(local.render.filepath, "//../Renders/Student Two/")
        self.assertTrue(renders.is_dir())

    def test_open_project_rejects_symlink_render_folder(self):
        outside = self.root / "outside"
        outside.mkdir()
        try:
            (self.folder / "Renders").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks are unavailable")
        with self.assertRaisesRegex(ValueError, "Not a regular project folder"):
            self.operator(self.addon.CLASSROOM_OT_open_project).run(self.context)
        self.assertEqual(self.bpy.data.filepath, "")

    def test_teacher_file_requires_unlock(self):
        self.operator(self.addon.CLASSROOM_OT_open_project).run(self.context)
        with self.assertRaisesRegex(ValueError, "Unlock teacher mode"):
            self.operator(self.addon.CLASSROOM_OT_open_file).run(self.context)
        self.addon._teacher_root = self.root
        self.operator(self.addon.CLASSROOM_OT_open_file).run(self.context)
        self.assertEqual(Path(self.bpy.data.filepath).name, "Student One.blend")

    def test_project_and_file_selection_numbers_are_stable(self):
        before = self.addon.enum_items(["Project 1", "Project 2"])
        after = self.addon.enum_items(["Earlier", "Project 1", "Project 2"])
        self.assertEqual([item[3] for item in before], [item[3] for item in after[1:]])

    def test_view_change_saves_preferences_and_reports_failure(self):
        with patch.object(self.bpy.ops.wm, "save_userpref", return_value={"FINISHED"}) as save:
            self.addon.view_changed(self.prefs, self.context)
            save.assert_called_once()
            self.assertEqual(self.addon._view_save_error, "")
        with patch.object(self.bpy.ops.wm, "save_userpref", return_value={"CANCELLED"}):
            self.addon.view_changed(self.prefs, self.context)
            self.assertIn("Could not remember view", self.addon._view_save_error)

    def test_view_shows_only_its_own_commands(self):
        class Layout:
            def __init__(self):
                self.operators = []
                self.properties = []

            def prop(self, obj, name, **kwargs):
                self.properties.append(name)

            def operator(self, name, **kwargs):
                self.operators.append(name)

            def label(self, **kwargs):
                pass

            def box(self):
                return self

            def separator(self):
                pass

        panel = self.addon.CLASSROOM_PT_panel()
        panel.layout = Layout()
        panel.draw(self.context)
        self.assertEqual(panel.layout.properties[0], "view")
        self.assertIn("classroom.submit", panel.layout.operators)
        self.assertNotIn("classroom.unlock", panel.layout.operators)
        self.prefs.view = "TEACHER"
        self.core.initialize_teacher_code(self.root, "code")
        panel.layout = Layout()
        panel.draw(self.context)
        self.assertIn("classroom.unlock", panel.layout.operators)
        self.assertNotIn("classroom.submit", panel.layout.operators)

    def test_autosave_only_saves_dirty_active_work(self):
        self.operator(self.addon.CLASSROOM_OT_open_project).run(self.context)
        work = Path(self.bpy.data.filepath)
        with patch.object(self.bpy.ops.wm, "save_mainfile", return_value={"FINISHED"}) as save:
            self.assertEqual(self.addon.autosave_wip(), 300.0)
            save.assert_not_called()
            self.bpy.data.is_dirty = True
            self.bpy.data.filepath = str(self.folder / "Template" / "starter.blend")
            self.addon.autosave_wip()
            save.assert_not_called()
            self.bpy.data.filepath = str(work)
            self.addon.autosave_wip()
            save.assert_called_once()
            self.operator(self.addon.CLASSROOM_OT_submit).run(self.context)
            self.addon.autosave_wip()
            save.assert_called_once()

    def test_autosave_reports_failure_and_retries(self):
        self.operator(self.addon.CLASSROOM_OT_open_project).run(self.context)
        work = Path(self.bpy.data.filepath)
        self.bpy.data.is_dirty = True
        with patch.object(self.bpy.ops.wm, "save_mainfile", return_value={"CANCELLED"}) as save:
            self.addon.autosave_wip()
            self.assertIn("Autosave failed", self.addon._autosave_error)
            save.assert_called_once()
            work.unlink()
            self.addon.autosave_wip()
            self.assertIn("unavailable", self.addon._autosave_error)
            save.assert_called_once()
        work.write_bytes(b"work")
        with patch.object(self.bpy.ops.wm, "save_mainfile", return_value={"FINISHED"}):
            self.addon.autosave_wip()
            self.assertEqual(self.addon._autosave_error, "")

    def test_opening_another_file_ends_autosave_session(self):
        self.operator(self.addon.CLASSROOM_OT_open_project).run(self.context)
        self.bpy.data.is_dirty = True
        self.addon.clear_active_work(None)
        with patch.object(self.bpy.ops.wm, "save_mainfile") as save:
            self.addon.autosave_wip()
            save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
