#!/usr/bin/env python3
"""On-device OCR for an X11 window or screen region using Tesseract.

Output coordinates are window-relative with ``--app`` and absolute with
``--region``. Feed them to ``cu.py click`` with the same target mode.
"""
from __future__ import annotations

import argparse
import csv
import io
import os
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from cu import capture_image, parse_region
from x11 import command, run


@dataclass
class Line:
    words: list[str] = field(default_factory=list)
    left: int = 10**9
    top: int = 10**9
    right: int = 0
    bottom: int = 0
    confidences: list[float] = field(default_factory=list)

    def add(self, text: str, left: int, top: int, width: int, height: int, confidence: float) -> None:
        self.words.append(text)
        self.left = min(self.left, left); self.top = min(self.top, top)
        self.right = max(self.right, left + width); self.bottom = max(self.bottom, top + height)
        if confidence >= 0: self.confidences.append(confidence)

    @property
    def text(self) -> str:
        return " ".join(self.words)

    @property
    def confidence(self) -> float:
        return sum(self.confidences) / len(self.confidences) / 100 if self.confidences else 0.0


def recognize_with_library(image, fast: bool) -> list[Line]:
    try:
        import tesserocr
    except ImportError as exc:
        raise SystemExit("Tesseract CLI and tesserocr are both unavailable; run setup.sh") from exc
    mode = tesserocr.PSM.SPARSE_TEXT if fast else tesserocr.PSM.AUTO
    lines: list[Line] = []
    tessdata = Path(__file__).resolve().parents[1] / "tessdata"
    api_options = {"psm": mode}
    if (tessdata / "eng.traineddata").exists():
        api_options["path"] = str(tessdata)
    with tesserocr.PyTessBaseAPI(**api_options) as api:
        api.SetImage(image)
        api.Recognize()
        iterator = api.GetIterator()
        if iterator is None:
            return []
        level = tesserocr.RIL.TEXTLINE
        while True:
            text = (iterator.GetUTF8Text(level) or "").strip()
            bounds = iterator.BoundingBox(level)
            if text and bounds:
                left, top, right, bottom = bounds
                line = Line()
                line.add(text, left, top, right - left, bottom - top, iterator.Confidence(level))
                lines.append(line)
            if not iterator.Next(level):
                break
    return sorted(lines, key=lambda line: (line.top, line.left))


def recognize(image, fast: bool) -> list[Line]:
    if not shutil.which("tesseract"):
        return recognize_with_library(image, fast)
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        path = Path(tmp.name)
    try:
        image.save(path)
        psm = "11" if fast else "3"
        result = run(
            [command("tesseract"), str(path), "stdout", "--psm", psm, "tsv"],
            capture_output=True,
        )
    finally:
        path.unlink(missing_ok=True)

    grouped: dict[tuple[str, str, str, str], Line] = {}
    reader = csv.DictReader(io.StringIO(result.stdout), delimiter="\t")
    for row in reader:
        text = (row.get("text") or "").strip()
        if not text:
            continue
        try:
            confidence = float(row.get("conf", "-1"))
            left, top = int(row["left"]), int(row["top"])
            width, height = int(row["width"]), int(row["height"])
        except (ValueError, KeyError, TypeError):
            continue
        key = tuple(row.get(name, "") for name in ("page_num", "block_num", "par_num", "line_num"))
        grouped.setdefault(key, Line()).add(text, left, top, width, height, confidence)
    return sorted(grouped.values(), key=lambda line: (line.top, line.left))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--app", default=os.environ.get("CU_APP"), help="app/class/title (default: focused window)")
    parser.add_argument("--region", type=parse_region, help="X,Y,W,H in absolute screen coordinates")
    parser.add_argument("--find", help="only print lines containing this text")
    parser.add_argument("--fast", action="store_true", help="use sparse-text mode")
    args = parser.parse_args()
    if args.region and args.app:
        parser.error("use either --app or --region, not both")

    image, target = capture_image(args.app, args.region, screen=bool(args.region))
    lines = recognize(image, args.fast)
    needle = args.find.casefold() if args.find else None
    origin = "screen" if args.region else f"window-relative ({target['app']})"
    print(f"# {len(lines)} lines, coords {origin}, format: cx,cy  text  [w x h conf]")
    for line in lines:
        if needle and needle not in line.text.casefold():
            continue
        cx = (line.left + line.right) // 2
        cy = (line.top + line.bottom) // 2
        if args.region:
            cx += target["x"]; cy += target["y"]
        print(
            f"{cx:>5},{cy:<5} {line.text}  "
            f"[{line.right - line.left}x{line.bottom - line.top} {line.confidence:.2f}]"
        )


if __name__ == "__main__":
    main()
