"""Build installable Blender extension and legacy add-on ZIPs."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("__init__.py", "core.py", "blender_manifest.toml")


def build(destination, prefix):
    with ZipFile(destination, "w", compression=ZIP_DEFLATED) as archive:
        for name in SOURCES:
            info = ZipInfo(prefix + name, (2024, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, (ROOT / "classroom_addon" / name).read_bytes())


if __name__ == "__main__":
    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    build(output / "classroom-extension.zip", "")
    build(output / "classroom-legacy-addon.zip", "classroom_addon/")
