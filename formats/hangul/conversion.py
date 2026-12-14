import json

from PIL import Image

from core.files import NODE, ROOT, input_file
from core.rendering import run


def hangul(p, action, out=""):
    return run(NODE, ROOT / "formats/hangul/render.mjs", p, action, out)


def convert_hangul(a, target):
    p = input_file(a["path"])
    mode = {(".hwp", ".hwpx"): "convert", (".hwpx", ".hwp"): "binary"}.get(
        (p.suffix.lower(), target.suffix)
    )
    if not mode:
        raise ValueError("HWP와 HWPX 사이에서만 변환할 수 있습니다.")
    hangul(p, mode, target)
    pages = json.loads(hangul(target, "text"))
    if not pages:
        raise ValueError("결과에 쪽이 없습니다.")
    return dict(
        pages=len(pages), warning="바이너리 변환 후 표·글꼴·도형 배치를 확인하세요."
    )


def export_pdf(p, tmp):

    hangul(p, "render", tmp.parent)
    images = [
        Image.open(i).convert("RGB") for i in sorted(tmp.parent.glob("page-*.png"))
    ]
    images[0].save(tmp, save_all=True, append_images=images[1:], resolution=160)
    return {"pages": len(images), "rasterized": True}
