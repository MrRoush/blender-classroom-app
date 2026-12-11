bl_info = {
    "name": "Classroom Projects",
    "author": "Blender Classroom contributors",
    "version": (1, 0, 0),
    "blender": (3, 6, 0),
    "location": "View3D > Sidebar > Classroom",
    "description": "Open and submit projects on a classroom shared folder",
    "category": "3D View",
}

import os
from pathlib import Path
import tempfile
import zlib

import bpy
from bpy.app.handlers import persistent
from bpy.props import EnumProperty, PointerProperty, StringProperty
from bpy.types import AddonPreferences, Operator, Panel, PropertyGroup

from . import core


_teacher_root = None
_enum_cache = {}
_active_work_path = None
_autosave_error = ""
_view_save_error = ""
AUTOSAVE_INTERVAL = 300.0


def enum_items(names):
    key = tuple(names)
    if key not in _enum_cache:
        used = set()
        items = []
        for name in names:
            number = zlib.crc32(name.encode("utf-8")) & 0x7fffffff
            while number in used or number == 0:
                number = (number + 1) & 0x7fffffff
            used.add(number)
            items.append((name, name, "", number))
        _enum_cache[key] = items
    return _enum_cache[key]


def preferences(context):
    return context.preferences.addons[__package__].preferences


def root_path(context):
    value = preferences(context).server_folder
    if not os.path.isabs(os.path.expanduser(value)):
        raise ValueError("Choose an absolute shared folder path.")
    return core.server_path(value)


def project(context):
    return core.project_path(root_path(context), preferences(context).project)


def teacher_unlocked(context):
    return _teacher_root == root_path(context)


def project_items(self, context):
    try:
        names = core.projects(root_path(context))
        return enum_items(names)
    except (OSError, ValueError, AttributeError):
        return []


def file_items(self, context):
    try:
        folder = project(context) / preferences(context).file_category
        names = [path.name for path in core.blend_files(folder)]
        return enum_items(names)
    except (OSError, ValueError, AttributeError):
        return []


def open_blend(path):
    result = bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    if "FINISHED" not in result:
        raise RuntimeError("Blender could not open the project.")


def save_copy_exclusive(target):
    core.ensure_folder(target.parent)
    fd, name = tempfile.mkstemp(prefix=".classroom-", suffix=".blend", dir=target.parent)
    os.close(fd)
    temporary = Path(name)
    try:
        result = bpy.ops.wm.save_as_mainfile(
            filepath=str(temporary), copy=True, relative_remap=True
        )
        if "FINISHED" not in result:
            raise RuntimeError("Blender could not save the project.")
        core.copy_exclusive(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
        Path(name + "1").unlink(missing_ok=True)


def current_work_path(context):
    target = core.work_path(project(context), preferences(context).student)
    core.check_regular_target(target)
    if not bpy.data.filepath or Path(bpy.data.filepath).resolve() != target.resolve():
        raise ValueError("Open your project first and select the same project and name.")
    return target


def server_folder_changed(self, context):
    global _teacher_root
    _teacher_root = None


def view_changed(self, context):
    global _view_save_error
    try:
        if "FINISHED" not in bpy.ops.wm.save_userpref():
            raise RuntimeError("Blender could not save preferences.")
        _view_save_error = ""
    except RuntimeError as exc:
        _view_save_error = f"Could not remember view: {exc}"


def redraw_classroom():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


@persistent
def clear_active_work(_):
    global _active_work_path
    _active_work_path = None


def autosave_wip():
    global _autosave_error
    if _active_work_path is None or not bpy.data.filepath or not bpy.data.is_dirty:
        return AUTOSAVE_INTERVAL
    try:
        if Path(bpy.data.filepath).resolve() != _active_work_path:
            return AUTOSAVE_INTERVAL
        core.check_regular_target(_active_work_path)
        if not _active_work_path.is_file():
            raise ValueError("The WIP file is unavailable on the shared folder.")
        if "FINISHED" not in bpy.ops.wm.save_mainfile():
            raise RuntimeError("Blender could not save the WIP.")
        _autosave_error = ""
    except (OSError, ValueError, RuntimeError) as exc:
        _autosave_error = f"Autosave failed: {exc}"
        print(_autosave_error)
    redraw_classroom()
    return AUTOSAVE_INTERVAL


class ClassroomPreferences(AddonPreferences):
    bl_idname = __package__

    view: EnumProperty(
        name="View",
        items=[("STUDENT", "Student", ""), ("TEACHER", "Teacher", "")],
        default="STUDENT",
        update=view_changed,
    )
    server_folder: StringProperty(
        name="Shared Folder", subtype="DIR_PATH", update=server_folder_changed
    )
    student: StringProperty(name="Name")
    project: EnumProperty(name="Project", items=project_items)
    file_category: EnumProperty(
        name="Files",
        items=[("WIP", "WIP", ""), ("Student Submissions", "Submissions", "")],
    )
    selected_file: EnumProperty(name="File", items=file_items)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "server_folder")
        layout.prop(self, "student")
        layout.label(text="Open the 3D Viewport sidebar and choose Classroom.")


class ClassroomSession(PropertyGroup):
    code: StringProperty(name="Teacher Code", subtype="PASSWORD", options={"SKIP_SAVE"})
    new_code: StringProperty(name="New Code", subtype="PASSWORD", options={"SKIP_SAVE"})
    confirm_code: StringProperty(name="Confirm Code", subtype="PASSWORD", options={"SKIP_SAVE"})


class ClassroomOperator:
    def execute(self, context):
        try:
            self.run(context)
        except (OSError, ValueError, RuntimeError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class CLASSROOM_OT_setup(ClassroomOperator, Operator):
    bl_idname = "classroom.setup"
    bl_label = "Set Up Teacher Code"
    bl_description = "Create the teacher code for this shared folder"

    def run(self, context):
        global _teacher_root
        session = context.window_manager.classroom_session
        try:
            root = root_path(context)
            if session.new_code != session.confirm_code:
                raise ValueError("Teacher codes do not match.")
            core.initialize_teacher_code(root, session.new_code)
            _teacher_root = root
            self.report({"INFO"}, "Teacher code configured.")
        finally:
            session.new_code = ""
            session.confirm_code = ""


class CLASSROOM_OT_unlock(ClassroomOperator, Operator):
    bl_idname = "classroom.unlock"
    bl_label = "Unlock Teacher Mode"

    def run(self, context):
        global _teacher_root
        session = context.window_manager.classroom_session
        try:
            root = root_path(context)
            if not core.verify_teacher_code(root, session.code):
                raise ValueError("Incorrect teacher code.")
            _teacher_root = root
            self.report({"INFO"}, "Teacher mode unlocked.")
        finally:
            session.code = ""


class CLASSROOM_OT_lock(Operator):
    bl_idname = "classroom.lock"
    bl_label = "Lock Teacher Mode"

    def execute(self, context):
        global _teacher_root
        _teacher_root = None
        return {"FINISHED"}


class CLASSROOM_OT_change_code(ClassroomOperator, Operator):
    bl_idname = "classroom.change_code"
    bl_label = "Change Teacher Code"

    def run(self, context):
        session = context.window_manager.classroom_session
        try:
            root = root_path(context)
            if not teacher_unlocked(context):
                raise ValueError("Unlock teacher mode first.")
            if not core.verify_teacher_code(root, session.code):
                raise ValueError("Incorrect current teacher code.")
            if session.new_code != session.confirm_code:
                raise ValueError("Teacher codes do not match.")
            core.set_teacher_code(root, session.new_code)
            self.report({"INFO"}, "Teacher code changed.")
        finally:
            session.code = ""
            session.new_code = ""
            session.confirm_code = ""


class CLASSROOM_OT_open_project(ClassroomOperator, Operator):
    bl_idname = "classroom.open_project"
    bl_label = "Open My Project"
    bl_description = "Open your WIP or create one from the template"

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def run(self, context):
        global _active_work_path, _autosave_error
        folder = project(context)
        target = core.work_path(folder, preferences(context).student)
        renders = core.render_folder(folder, preferences(context).student)
        core.ensure_folder(target.parent)
        core.ensure_folder(renders.parent)
        core.ensure_folder(renders)
        core.check_regular_target(target)
        if target.exists():
            open_blend(target)
        else:
            template = core.template_path(folder)
            open_blend(template)
            save_copy_exclusive(target)
            open_blend(target)
        for scene in bpy.data.scenes:
            if scene.library is None:
                scene.render.filepath = f"//../Renders/{renders.name}/"
        _active_work_path = target.resolve()
        _autosave_error = ""


class CLASSROOM_OT_save_wip(ClassroomOperator, Operator):
    bl_idname = "classroom.save_wip"
    bl_label = "Save WIP"

    def run(self, context):
        global _autosave_error
        current_work_path(context)
        if "FINISHED" not in bpy.ops.wm.save_mainfile():
            raise RuntimeError("Blender could not save the WIP.")
        _autosave_error = ""
        self.report({"INFO"}, "WIP saved.")


class CLASSROOM_OT_submit(ClassroomOperator, Operator):
    bl_idname = "classroom.submit"
    bl_label = "Submit Project"
    bl_description = "Submit the current WIP without overwriting an existing submission"

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def run(self, context):
        global _active_work_path, _autosave_error
        work = current_work_path(context)
        target = core.submission_path(project(context), preferences(context).student)
        save_copy_exclusive(target)
        try:
            open_blend(target)
            work.unlink()
        except (OSError, RuntimeError) as exc:
            raise RuntimeError(
                f"Submission was saved, but opening it or removing the WIP failed: {exc}"
            ) from exc
        _active_work_path = None
        _autosave_error = ""
        self.report({"INFO"}, "Project submitted.")


class CLASSROOM_OT_open_file(ClassroomOperator, Operator):
    bl_idname = "classroom.open_file"
    bl_label = "Open Selected File"

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def run(self, context):
        if not teacher_unlocked(context):
            raise ValueError("Unlock teacher mode first.")
        prefs = preferences(context)
        files = core.blend_files(project(context) / prefs.file_category)
        selected = next((path for path in files if path.name == prefs.selected_file), None)
        if selected is None:
            raise ValueError("Select an available file.")
        open_blend(selected)


class CLASSROOM_PT_panel(Panel):
    bl_label = "Classroom Projects"
    bl_idname = "CLASSROOM_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Classroom"

    def draw(self, context):
        layout = self.layout
        prefs = preferences(context)
        session = context.window_manager.classroom_session
        layout.prop(prefs, "view")
        if _view_save_error:
            layout.label(text=_view_save_error, icon="ERROR")
        if _autosave_error:
            layout.label(text=_autosave_error, icon="ERROR")
        layout.prop(prefs, "server_folder")
        if prefs.view == "STUDENT":
            layout.prop(prefs, "student")
        layout.operator("wm.save_userpref", text="Save Preferences")
        try:
            root = root_path(context)
            core.projects(root)
        except (OSError, ValueError) as exc:
            layout.label(text=str(exc), icon="ERROR")
            return

        layout.prop(prefs, "project")
        if prefs.view == "STUDENT":
            layout.operator("classroom.open_project")
            layout.operator("classroom.save_wip")
            layout.operator("classroom.submit")
            return

        box = layout.box()
        box.label(text="Teacher")
        if teacher_unlocked(context):
            box.operator("classroom.lock")
            box.prop(prefs, "file_category")
            try:
                core.blend_files(project(context) / prefs.file_category)
                box.prop(prefs, "selected_file")
                box.operator("classroom.open_file")
            except (OSError, ValueError) as exc:
                box.label(text=str(exc), icon="ERROR")
            box.separator()
            box.label(text="Change Teacher Code")
            box.prop(session, "code", text="Current Code")
            box.prop(session, "new_code")
            box.prop(session, "confirm_code")
            box.operator("classroom.change_code")
        elif not (root / core.CONFIG_NAME).exists():
            box.label(text="First-time setup")
            box.prop(session, "new_code")
            box.prop(session, "confirm_code")
            box.operator("classroom.setup")
        else:
            box.prop(session, "code")
            box.operator("classroom.unlock")


classes = (
    ClassroomPreferences,
    ClassroomSession,
    CLASSROOM_OT_setup,
    CLASSROOM_OT_unlock,
    CLASSROOM_OT_lock,
    CLASSROOM_OT_change_code,
    CLASSROOM_OT_open_project,
    CLASSROOM_OT_save_wip,
    CLASSROOM_OT_submit,
    CLASSROOM_OT_open_file,
    CLASSROOM_PT_panel,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.classroom_session = PointerProperty(type=ClassroomSession)
    bpy.app.handlers.load_post.append(clear_active_work)
    bpy.app.timers.register(autosave_wip, first_interval=AUTOSAVE_INTERVAL, persistent=True)


def unregister():
    global _teacher_root, _active_work_path, _autosave_error, _view_save_error
    if bpy.app.timers.is_registered(autosave_wip):
        bpy.app.timers.unregister(autosave_wip)
    bpy.app.handlers.load_post.remove(clear_active_work)
    _teacher_root = None
    _active_work_path = None
    _autosave_error = ""
    _view_save_error = ""
    del bpy.types.WindowManager.classroom_session
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
