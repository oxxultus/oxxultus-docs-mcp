"""One headless LibreOfficeKit instance per conversion. Use the stable C API only."""

import ctypes as C
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "runtime/native/office"
PTR = C.c_void_p
STR = C.c_char_p
Drop = C.CFUNCTYPE(None, PTR)


class Office(C.Structure):
    _fields_ = [
        ("size", C.c_size_t),
        ("destroy", Drop),
        ("load", C.CFUNCTYPE(PTR, PTR, STR)),
        ("error", C.CFUNCTYPE(STR, PTR)),
        ("load_options", C.CFUNCTYPE(PTR, PTR, STR, STR)),
    ]


class Doc(C.Structure):
    _fields_ = [
        ("size", C.c_size_t),
        ("destroy", Drop),
        ("save_as", C.CFUNCTYPE(C.c_int, PTR, STR, STR, STR)),
    ]


def api(p, kind):
    vtable = C.cast(p, C.POINTER(C.POINTER(kind))).contents.contents
    if vtable.size < C.sizeof(kind):
        raise RuntimeError("Unsupported LibreOfficeKit API")
    return vtable


def convert(src, dest):
    program = BUNDLE / "MacOS"
    os.environ.update(
        SAL_USE_VCLPLUGIN="svp",
        LANG="en_US.UTF-8",
        URE_BOOTSTRAP="vnd.sun.star.pathname:"
        + str(BUNDLE / "Resources/fundamentalrc"),
        FONTCONFIG_FILE=str(ROOT / "fonts.conf"),
        SAL_FONTPATH=str(ROOT / "fonts"),
        SAL_PRIVATE_FONTPATH=str(ROOT / "fonts"),
    )
    lib = C.CDLL(str(BUNDLE / "Frameworks/libsofficeapp.dylib"), mode=C.RTLD_GLOBAL)
    lib.libreofficekit_hook_2.argtypes = [STR, STR]
    lib.libreofficekit_hook_2.restype = PTR
    profile = (dest.parent / "lo-profile").as_uri()
    office = lib.libreofficekit_hook_2(str(program).encode("utf-8"), profile.encode())
    if not office:
        raise RuntimeError("LibreOfficeKit initialization failed")
    service = api(office, Office)
    try:
        doc = service.load_options(
            office, src.as_uri().encode(), b"Hidden=true,ReadOnly=true,Silent=true"
        )
        if not doc:
            raise ValueError("Office document could not be opened")
        data = api(doc, Doc)
        try:
            if not data.save_as(doc, dest.as_uri().encode(), b"pdf", None):
                raise ValueError("PDF conversion failed")
        finally:
            data.destroy(doc)
    finally:
        service.destroy(office)


if __name__ == "__main__":
    # The worker owns the native libraries. Close the document and kit first,
    # then skip Python's second cleanup of LibreOffice's process-global state.
    try:
        convert(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
    except Exception as e:
        print(str(e), file=sys.stderr, flush=True)
        os._exit(1)
    os._exit(0)
