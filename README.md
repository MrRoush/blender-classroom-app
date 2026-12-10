# Blender Classroom

A Blender add-on for opening, saving, submitting, and reviewing classroom projects on a shared filesystem.

## Install

1. Make a ZIP containing the `classroom_addon` folder (not just its contents).
2. In Blender, choose **Edit > Preferences > Add-ons > Install**, select the ZIP, and enable **Classroom Projects**. In Blender versions with the newer Extensions interface, use **Install from Disk**.
3. Open the 3D Viewport sidebar with **N** and choose the **Classroom** tab. Enter the shared server folder and your name. The folder must be mounted and accessible from each computer.

The add-on targets Blender 3.6 and later. Settings are local to the Blender installation; use **Save Preferences** in Blender to retain them.

## Server setup

Create one directory per project under the shared folder:

```text
localserver/
  Project 1/
    Template/
      starter.blend
    WIP/
    Student Submissions/
  Project 2/
    Template/
    WIP/
    Student Submissions/
```

Each `Template` must contain exactly one `.blend` file. The add-on creates missing WIP and submission directories when needed. Pack resources into the template where possible, or keep external resources on the shared server using relative paths. All computers need read/write access appropriate to their users.

Set or change the teacher code from a terminal on a trusted administrator's machine:

```sh
python3 classroom_addon/core.py --set-teacher-code /path/to/localserver
```

The command prompts for the code without displaying it and writes a salted password hash to `.classroom-teacher.json` in the server folder. Students need read access to that file for the add-on to check the code; only an administrator should have write access. Back up or rerun the command if the code is lost.

**Security:** The code only controls the add-on's teacher interface. It does not prevent students from reading, changing, or deleting files directly on the share, impersonating another name, or modifying the add-on. The hash can also be attacked offline by anyone who can read it. Use filesystem/network permissions and a strong code; this add-on is not an authentication or access-control system.

## Student workflow

Enter your name, select a project, and choose **Open My Project**. If your WIP exists it opens; otherwise the template opens and a personal WIP file is created immediately, so normal Blender saves do not overwrite the template. Opening replaces the current file after confirmation.

Use **Save WIP** or Blender's normal save while working. The WIP is named after the student; use the same name on every computer. Names must contain only letters, numbers, spaces, hyphens, or underscores. Names are not authenticated, so teachers should assign distinct names.

Choose **Submit Project** to save the current work into `Student Submissions` and remove its WIP. Existing submissions are never overwritten by the add-on; a teacher must move or rename an existing submission before a student can submit again. After submission, Blender's current file is the submission, so further ordinary saves will modify that file. Open a project again to start a new WIP.

## Teacher workflow

Enter the teacher code in the sidebar and unlock teacher mode. Select a project and either **WIP** or **Submissions**, then select a file and choose **Open Selected File**. Opening replaces the current file in the same Blender window after confirmation. Teacher mode is local to the running Blender process and can be locked again.

Only open files from trusted sources. The add-on disables automatic Python script execution and does not load the saved UI when opening a project.
