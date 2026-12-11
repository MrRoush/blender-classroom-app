"""Filesystem and teacher-code helpers, independent of Blender."""

import argparse
import getpass
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import shutil
import tempfile


CONFIG_NAME = ".classroom-teacher.json"
ITERATIONS = 600_000


def server_path(value):
    root = Path(value).expanduser()
    if not value.strip() or not root.is_dir():
        raise ValueError("Choose an existing shared server folder.")
    return root.resolve()


def student_name(value):
    name = " ".join(value.split())
    if not name or len(name) > 80 or not all(
        char.isalnum() or char in " _-" for char in name
    ):
        raise ValueError("Name must be 1-80 letters, numbers, spaces, hyphens or underscores.")
    return name


def projects(root):
    return sorted(
        (path.name for path in root.iterdir() if path.is_dir() and not path.is_symlink()),
        key=str.casefold,
    )


def project_path(root, name):
    if name not in projects(root):
        raise ValueError("Select an available project.")
    return root / name


def work_path(project, student):
    return project / "WIP" / (student_name(student) + ".blend")


def submission_path(project, student):
    return project / "Student Submissions" / (student_name(student) + ".blend")


def render_folder(project, student):
    return project / "Renders" / student_name(student)


def blend_files(folder):
    if not folder.exists():
        return []
    if not folder.is_dir() or folder.is_symlink():
        raise ValueError(f"Not a regular project folder: {folder}")
    return sorted(
        (path for path in folder.iterdir()
         if path.is_file() and not path.is_symlink() and path.suffix.lower() == ".blend"),
        key=lambda path: path.name.casefold(),
    )


def template_path(project):
    templates = blend_files(project / "Template")
    if len(templates) != 1:
        raise ValueError("The Template folder must contain exactly one .blend file.")
    return templates[0]


def ensure_folder(folder):
    folder.mkdir(exist_ok=True)
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError(f"Not a regular project folder: {folder}")


def check_regular_target(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"Not a regular file: {path}")


def copy_exclusive(source, target):
    try:
        destination = target.open("xb")
    except FileExistsError as exc:
        raise ValueError(f"File already exists: {target.name}") from exc
    try:
        with destination, source.open("rb") as file:
            shutil.copyfileobj(file, destination)
    except BaseException:
        target.unlink()
        raise


def teacher_config(code):
    if not code:
        raise ValueError("Teacher code cannot be empty.")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", code.encode("utf-8"), salt, ITERATIONS)
    return {"algorithm": "pbkdf2_sha256", "iterations": ITERATIONS,
            "salt": salt.hex(), "digest": digest.hex()}


def initialize_teacher_code(root, code):
    config = teacher_config(code)
    target = root / CONFIG_NAME
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError as exc:
        raise ValueError("Teacher code is already configured on this server.") from exc
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(config, file)
            file.write("\n")
        os.chmod(target, 0o644)
    except BaseException:
        target.unlink()
        raise


def set_teacher_code(root, code):
    config = teacher_config(code)
    # Keep the hash readable according to the server's normal umask/ACL.
    fd, temporary = tempfile.mkstemp(prefix=".classroom-teacher-", dir=root)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(config, file)
            file.write("\n")
        # mkstemp starts private; explicitly allow students to read the hash.
        os.chmod(temporary, 0o644)
        os.replace(temporary, root / CONFIG_NAME)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def verify_teacher_code(root, code):
    try:
        with (root / CONFIG_NAME).open(encoding="utf-8") as file:
            config = json.load(file)
        iterations = config["iterations"]
        salt = bytes.fromhex(config["salt"])
        expected = bytes.fromhex(config["digest"])
        if (config["algorithm"] != "pbkdf2_sha256" or type(iterations) is not int
                or not 1 <= iterations <= 2_000_000 or len(salt) != 16
                or len(expected) != 32):
            raise ValueError("Invalid teacher code configuration.")
    except FileNotFoundError as exc:
        raise ValueError("Teacher code has not been configured on this server.") from exc
    except (KeyError, TypeError, json.JSONDecodeError, ValueError) as exc:
        raise ValueError("Invalid teacher code configuration.") from exc
    actual = hashlib.pbkdf2_hmac("sha256", code.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(actual, expected)


def main():
    parser = argparse.ArgumentParser(description="Configure a Blender Classroom server.")
    parser.add_argument("--set-teacher-code", required=True, metavar="SERVER_FOLDER")
    args = parser.parse_args()
    try:
        root = server_path(args.set_teacher_code)
        code = getpass.getpass("New teacher code: ")
        if code != getpass.getpass("Confirm teacher code: "):
            raise ValueError("Codes do not match.")
        set_teacher_code(root, code)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    print(f"Teacher code configured for {root}.")


if __name__ == "__main__":
    main()
