# Blender Classroom

A Blender add-on for opening, saving, submitting, and reviewing classroom projects on a shared filesystem.

## Install

1. Download the appropriate ZIP: [Blender 4.2 and later](dist/classroom-extension.zip) or [Blender 3.6–4.1](dist/classroom-legacy-addon.zip). On GitHub, open the link and choose **Download raw file**. Do not unzip it.
2. In Blender 4.2 or later, choose **Edit > Preferences > Get Extensions**, open the top-right menu and choose **Install from Disk**. For Blender 3.6–4.1, choose **Edit > Preferences > Add-ons > Install**. Select the ZIP and enable **Classroom Projects** if needed.
3. Open the 3D Viewport sidebar with **N** and choose the **Classroom** tab. Choose **Student** or **Teacher** at the top, then browse to the shared folder. Students also enter their name. The folder must already be mounted and accessible from each computer. Choose **Save Preferences** to keep these settings on that computer.

Install the add-on on each computer; it is not installed by opening a template. Shared folder paths may differ between computers, so each user should choose the locally accessible path. The default view is Student. Changing the view saves Blender's preferences immediately, including other current preference settings, so the selected view remains after restarting Blender. Teacher view still requires the teacher code.

## Server setup

Create one directory per project under the shared folder:

```text
localserver/
  Project 1/
    Template/
      starter.blend
    WIP/
    Student Submissions/
    Renders/
  Project 2/
    Template/
    WIP/
    Student Submissions/
    Renders/
```

Each `Template` must contain exactly one `.blend` file. The add-on creates missing WIP, submission, and render directories when needed. Pack resources into the template where possible, or keep external resources on the shared server using relative paths. All computers need read/write access appropriate to their users.

Before giving students access, the teacher selects the shared folder in the Classroom sidebar, enters and confirms a teacher code under **First-time setup**, and chooses **Set Up Teacher Code**. This creates `.classroom-teacher.json` in the shared folder and unlocks teacher mode on that computer. It does not create the project folders or templates; create those using the file manager and save a starter `.blend` in each `Template` folder.

The code is stored as a salted password hash, not in the template. Students need read access to the configuration file for the add-on to check the code; only an administrator should have write access to it and the shared folder root. Users need appropriate access to their project folders. An unlocked teacher can change the code in the sidebar by entering the current code. If it is lost, a trusted administrator can remove the configuration file and repeat first-time setup. Keep a backup of the configuration file.

**Security:** The code only controls the add-on's teacher interface. It does not prevent students from reading, changing, or deleting files directly on the share, impersonating another name, or modifying the add-on. The hash can also be attacked offline by anyone who can read it. Use filesystem/network permissions and a strong code; this add-on is not an authentication or access-control system.

## Student workflow

Enter your name, select a project, and choose **Open My Project**. If your WIP exists it opens; otherwise the template opens and a personal WIP file is created immediately, so normal Blender saves do not overwrite the template. Opening replaces the current file after confirmation.

Opening your project sets the output path for each local scene to `Renders/<student name>/` in that project on the shared folder, including when reopening an existing WIP. Render Animation runs on your computer but writes its frames or video there in the format selected in Blender's Output Properties. The relative path also works after submission and when the share is mounted at a different location. Linked scenes are not changed. Blender's normal overwrite and file-format settings apply, so rename or move previous renders to keep them. If you change the output path in Blender, renders use your new path until you open the project again. Still images rendered with Render Image must be saved manually.

Use **Save WIP** or Blender's normal save while working. The WIP is named after the student; use the same name on every computer. Names must contain only letters, numbers, spaces, hyphens, or underscores. Names are not authenticated, so teachers should assign distinct names.

After **Open My Project**, the add-on also checks every five minutes and saves unsaved changes to that WIP on the shared folder. The timer may be delayed while Blender is busy. It only saves the WIP opened with **Open My Project**, not other files or submissions. An autosave failure is shown in the Classroom sidebar and retried at the next check; keep Blender open and restore access to the shared folder, or save a separate local copy if needed. After opening another file or restarting Blender, use **Open My Project** again to resume WIP autosaving.

Autosave overwrites the current WIP and is not version history. Blender's separate recovery files can help after a crash, depending on Blender's recovery settings, but are not a replacement for server backups.

Choose **Submit Project** to save the current work into `Student Submissions` and remove its WIP. Existing submissions are never overwritten by the add-on; a teacher must move or rename an existing submission before a student can submit again. After submission, Blender's current file is the submission, so further ordinary saves will modify that file. Open a project again to start a new WIP.

## Teacher workflow

Choose **Teacher** view, enter the teacher code in the sidebar, and unlock teacher mode. Select a project and either **WIP** or **Submissions**, then select a file and choose **Open Selected File**. Opening replaces the current file in the same Blender window after confirmation. The view selection persists, but the teacher unlock is local to the running Blender process and can be locked again.

Only open files from trusted sources. The add-on disables automatic Python script execution and does not load the saved UI when opening a project.

## Building packages

After changing add-on files, run `python3 tools/build_packages.py` to regenerate the two ZIPs in `dist`. Teachers installing the prepared ZIPs do not need Python or a terminal.
