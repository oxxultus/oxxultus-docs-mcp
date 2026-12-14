"""Prepare an isolated checkout. No MCP client configuration is modified."""

import argparse
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tarfile
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "runtime"
WIN = sys.platform == "win32"


def binary(name):
    path = shutil.which(name)
    if not path:
        raise SystemExit(f"{name} is required")
    return path


def fetch(url, limit=40_000_000):
    data = subprocess.check_output(
        [
            binary("curl.exe" if WIN else "curl"),
            "-fsSL",
            "--proto",
            "=https",
            "--max-time",
            "90",
            "--max-filesize",
            str(limit),
            url,
        ]
    )
    if len(data) > limit:
        raise RuntimeError("Download too large")
    return data


def store(path, data, sha):
    if hashlib.sha256(data).hexdigest() != sha:
        raise RuntimeError(
            f"Unexpected checksum for {path.name}. Review the upstream release."
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def resources():
    fonts = "https://raw.githubusercontent.com/notofonts/noto-cjk/main/Sans/"
    name = "NotoSansCJKkr-Regular.otf"
    store(
        R / "fonts" / name,
        fetch(fonts + "OTF/Korean/" + name),
        "6bcb2a0703aa137e874fc2dffa85f6c21ba9a67fa329e81b8c801663af7e992a",
    )
    store(
        R / "fonts/OFL.txt",
        fetch(fonts + "LICENSE"),
        "6a73f9541c2de74158c0e7cf6b0a58ef774f5a780bf191f2d7ec9cc53efe2bf2",
    )
    if WIN:
        for code, sha in [
            ("eng", "45b4cb346724ac1774f1c36f42f182b887bcdb28ebe63e6fff90ac41f3fcff91"),
            ("kor", "78c21276ab14c9bb734d83be1055d9fe5469a4e7e977c51ad385be5737e61126"),
        ]:
            name = code + ".traineddata.gz"
            data = fetch(
                f"https://registry.npmjs.org/@tesseract.js-data/{code}/-/{code}-1.0.0.tgz"
            )
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as arc:
                item = arc.extractfile("package/4.0.0_best_int/" + name)
                store(R / "ocr" / name, item.read(15_000_000), sha)
    else:
        subprocess.run(
            [
                binary("swiftc"),
                "-O",
                ROOT / "native/Scan.swift",
                "-o",
                R / "bin/oxx-scan",
            ],
            check=True,
        )
        (ROOT / "fonts").mkdir(exist_ok=True)
        link = ROOT / "fonts/AppleSDGothicNeo.ttc"
        if not link.exists():
            link.symlink_to("/System/Library/Fonts/AppleSDGothicNeo.ttc")


def office(source):
    src = source.expanduser().resolve()
    if not WIN and (src / "Contents").is_dir():
        src = src / "Contents"
    lib = "program/mergedlo.dll" if WIN else "Frameworks/libsofficeapp.dylib"
    if not (src / lib).is_file():
        raise SystemExit("Expected LibreOffice library at " + str(src / lib))
    dst = R / "native/office"
    if src == dst:
        raise SystemExit("Use a separate LibreOffice directory.")
    if WIN:
        for item in ("program", "share", "presets"):
            if (src / item).is_dir():
                shutil.copytree(
                    src / item,
                    dst / item,
                    dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns(
                        "*.exe",
                        "*.com",
                        "*.bin",
                        "extensions",
                        "python-core-*",
                        "*.pdb",
                        "*.bat",
                        "*.cmd",
                    ),
                )
        (dst / "share/extensions").mkdir(exist_ok=True)
        shutil.copy2(dst / "program/soffice.ini", dst / "program/oxx-render.ini")
        subprocess.run(
            [
                binary("zig"),
                "cc",
                "-target",
                "x86_64-windows-gnu",
                "-Os",
                "-s",
                ROOT / "native/render-win.c",
                "-o",
                dst / "program/oxx-render.exe",
            ],
            check=True,
        )
    else:
        for item in ("Frameworks", "Resources"):
            shutil.copytree(src / item, dst / item, dirs_exist_ok=True, symlinks=True)
        (dst / "MacOS").mkdir(exist_ok=True)
    for item in ("LICENSE.html", "license.txt", "NOTICE", "CREDITS.fodt"):
        if (src / item).is_file():
            shutil.copy2(src / item, dst / item)


def main():
    cmd = argparse.ArgumentParser()
    cmd.add_argument(
        "--office",
        type=Path,
        help="LibreOffice.app or Windows LibreOffice installation directory",
    )
    args = cmd.parse_args()
    if sys.version_info[:2] != (3, 12) or sys.platform not in ("win32", "darwin"):
        raise SystemExit("Use Python 3.12 on macOS or Windows x64.")
    if R.is_symlink() or (R.exists() and not (R / ".source-build").is_file()):
        raise SystemExit(
            "Use a clean checkout. An existing portable runtime will not be modified."
        )
    node = binary("node")
    npm = binary("npm.cmd" if WIN else "npm")
    if (
        int(
            subprocess.check_output([node, "-p", 'process.versions.node.split(".")[0]'])
        )
        < 22
    ):
        raise SystemExit("Use Node.js 22 or later.")
    os.chdir(ROOT)
    (R / "bin").mkdir(exist_ok=True, parents=True)
    (R / ".source-build").touch()
    local_node = R / "bin" / ("node.exe" if WIN else "node")
    if Path(node).resolve() != local_node.resolve():
        staging = local_node.with_suffix(".staging")
        staging.unlink(missing_ok=True)
        if WIN:
            shutil.copyfile(node, staging)
        else:
            # Homebrew's Node may load libnode relative to its original binary.
            staging.symlink_to(Path(node).absolute())
        staging.replace(local_node)
    subprocess.run([local_node, "--version"], check=True)
    venv.EnvBuilder(with_pip=True).create(R / "python")
    python = R / "python" / ("Scripts/python.exe" if WIN else "bin/python3")
    subprocess.run(
        [python, "-m", "pip", "install", "-r", "requirements.txt"], check=True
    )
    subprocess.run(
        [npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"], check=True
    )
    subprocess.run([node, "build.mjs"], check=True)
    resources()
    if args.office:
        office(args.office)
    elif not (R / "native/office").exists():
        print(
            "Office page rendering disabled. Run setup again with --office for Word, Excel and PowerPoint preview and PDF export."
        )
    print("Ready. Run the configuration generator with node setup/config.mjs.")


if __name__ == "__main__":
    main()
