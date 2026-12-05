"""GM Material Release PDF 파서."""

from __future__ import annotations

import re
from io import BytesIO

from pypdf import PdfReader

from app.core.errors import AppError

WEEK_RE = re.compile(
    r"W\s*-\s*Week\s+(\d{1,2}/\d{1,2}/\d{2})(?:\s+\d{1,2}/\d{1,2}/\d{2})?\s+(\d)\s*-\s*(Firm|Planning)\s+([\d,]+)",
    re.IGNORECASE,
)


def _clean_desc(raw: str) -> str:
    text = re.sub(r"%2[0-9A-Fa-f]{2}", " ", raw or "")
    return re.sub(r"\s+", " ", text).strip()[:120]


def parse_material_release_pdf(raw: bytes) -> dict:
    if not raw:
        raise AppError("invalid_file", "빈 PDF입니다.")
    try:
        reader = PdfReader(BytesIO(raw))
    except Exception as exc:  # noqa: BLE001
        raise AppError("invalid_file", "PDF를 읽지 못했습니다.") from exc
    text = "\n".join((page.extract_text() or "") for page in reader.pages)
    if "Material Release" not in text and "Part Number" not in text:
        raise AppError("invalid_file", "GM Material Release PDF가 아닙니다.")

    release_number = ""
    release_date = ""
    horizon_from = ""
    horizon_to = ""
    ship_from_code = ""
    ship_from_name = ""
    ship_to_code = ""
    ship_to_address = ""
    material_issuer = ""

    m = re.search(r"Release Number\s+(\S+)", text)
    if m:
        release_number = m.group(1).strip()[:40]
    m = re.search(r"Release Date\s+(\S+)", text)
    if m:
        release_date = m.group(1).strip()[:20]
    m = re.search(r"Horizon Date From:\s*(\S+)\s+To:\s*(\S+)", text)
    if m:
        horizon_from = m.group(1).strip()[:20]
        horizon_to = m.group(2).strip()[:20]
    m = re.search(r"Ship From\s+(\S+)\s+(.+)", text)
    if m:
        ship_from_code = m.group(1).strip()[:40]
        ship_from_name = m.group(2).strip()[:120]
    m = re.search(r"Ship To\s+(\S+)\s+(.+)", text)
    if m:
        ship_to_code = m.group(1).strip()[:40]
        ship_to_address = m.group(2).strip()[:200]
    m = re.search(r"Material Issuer\s+(\S+)", text)
    if m:
        material_issuer = m.group(1).strip()[:40]

    parts: list[dict] = []
    current: dict | None = None
    for line in text.splitlines():
        line = line.strip()
        if re.match(r"Part Number\s+\d+$", line):
            if current and current["weeks"]:
                parts.append(current)
            current = {
                "part_number": line.split()[-1][:40],
                "part_name": "",
                "po_number": "",
                "weeks": [],
            }
            continue
        if current is None:
            continue
        if line.startswith("Internal Part Description "):
            current["part_name"] = _clean_desc(line.replace("Internal Part Description ", "", 1))
        elif line.startswith("Part Description ") and not current["part_name"]:
            current["part_name"] = _clean_desc(line.replace("Part Description ", "", 1))
        elif line.startswith("Purchase Order Number ") and not current["po_number"]:
            current["po_number"] = line.replace("Purchase Order Number ", "", 1).strip()[:40]
        else:
            wm = WEEK_RE.search(line)
            if wm:
                current["weeks"].append(
                    {
                        "week_start": wm.group(1),
                        "forecast_type": wm.group(3),
                        "qty": int(wm.group(4).replace(",", "")),
                    }
                )
    if current and current["weeks"]:
        parts.append(current)

    if not parts:
        raise AppError("invalid_file", "PDF에서 주차별 수주 수량을 찾지 못했습니다.")

    lines: list[dict] = []
    for part in parts:
        for week in part["weeks"]:
            lines.append(
                {
                    "part_number": part["part_number"],
                    "part_name": part["part_name"],
                    "po_number": part["po_number"],
                    "week_start": week["week_start"],
                    "forecast_type": week["forecast_type"],
                    "qty": week["qty"],
                }
            )

    return {
        "release_number": release_number,
        "release_date": release_date,
        "horizon_from": horizon_from,
        "horizon_to": horizon_to,
        "ship_from_code": ship_from_code,
        "ship_from_name": ship_from_name,
        "ship_to_code": ship_to_code,
        "ship_to_address": ship_to_address,
        "material_issuer": material_issuer,
        "parts": len(parts),
        "lines": lines,
    }
