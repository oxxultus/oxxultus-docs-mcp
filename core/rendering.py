import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from core.files import PYTHON, ROOT, WINDOWS


def run(*args):
    env = os.environ.copy()
    r = subprocess.run(
        args,
        capture_output=True,
        timeout=100,
        stdin=subprocess.DEVNULL,
        env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if r.returncode:
        raise ValueError(
            "문서 변환 실패. 문서가 암호화되었거나 손상되었는지 확인하세요."
        )
    return r.stdout


def office_pdf(p, work):
    if not (ROOT / "runtime/native/office").is_dir():
        raise ValueError(
            "Office 미리보기용 라이브러리가 없습니다. --office 설치 옵션을 확인하세요."
        )
    dest = work / "rendered.pdf"
    with tempfile.TemporaryDirectory(prefix="oxx-render-") as tmp:
        folder = Path(tmp)
        local = folder / ("input" + p.suffix.lower())
        shutil.copyfile(p, local)
        if WINDOWS:
            # The Windows filters require the main thread. Let our worker own
            # the event loop and keep the user's Office profile out of the process.
            program = ROOT / "runtime/native/office/program"
            args = [
                program / "oxx-render.exe",
                "--headless",
                "--nologo",
                "--norestore",
                "--nodefault",
                "--nofirststartwizard",
                "--convert-to",
                "pdf",
                "--outdir",
                ".",
                "-env:UserInstallation=" + (folder / "profile").as_uri(),
                local.name,
            ]
            env = dict(
                os.environ,
                URE_BOOTSTRAP="vnd.sun.star.pathname:"
                + str(program / "fundamental.ini"),
                SAL_DISABLESKIA="1",
                SAL_DISABLE_OPENCL="1",
            )
            env["PATH"] = str(program) + os.pathsep + env.get("PATH", "")
            for attempt in range(2):
                result = subprocess.run(
                    args,
                    cwd=folder,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    timeout=55,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                # A pristine profile may request one restart.
                if result.returncode != 81:
                    break
            pdf = folder / "input.pdf"
            if result.returncode or not pdf.is_file():
                raise ValueError(
                    f"Windows 문서 렌더링 실패 (코드 {result.returncode}). check.cmd로 진단하세요."
                )
            shutil.copyfile(pdf, dest)
        else:
            run(PYTHON, "-I", "-B", ROOT / "core/render_office.py", local, dest)
    if not dest.is_file() or dest.stat().st_size < 8:
        raise ValueError("PDF 변환 실패")
    return dest
