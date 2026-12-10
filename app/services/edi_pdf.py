"""영업 수주 EDI PDF 파서 (GM Material Release / DMAX·Hengst DELFOR)."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from io import BytesIO

from pypdf import PdfReader

from app.core.errors import AppError

WEEK_RE = re.compile(
    r"W\s*-\s*Week\s+(\d{1,2}/\d{1,2}/\d{2})(?:\s+\d{1,2}/\d{1,2}/\d{2})?\s+(\d)\s*-\s*(Firm|Planning)\s+([\d,]+)",
    re.IGNORECASE,
)

# Hengst 고객 품번 → 당사 제품코드
HENGST_PART_MAP = {
    "1438602356": "40009430",
    "1438602069": "40009429",
}

MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}


def _clean_desc(raw: str) -> str:
    text = re.sub(r"%2[0-9A-Fa-f]{2}", " ", raw or "")
    return re.sub(r"\s+", " ", text).strip()[:120]


def _extract_text(raw: bytes) -> str:
    if not raw:
        raise AppError("invalid_file", "빈 PDF입니다.")
    try:
        reader = PdfReader(BytesIO(raw))
    except Exception as exc:  # noqa: BLE001
        raise AppError("invalid_file", "PDF를 읽지 못했습니다.") from exc
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def _monday_of(dt: datetime) -> datetime:
    """해당 날짜가 속한 주의 월요일(월~일)."""
    # weekday(): Mon=0 ... Sun=6
    return dt - timedelta(days=dt.weekday())


def _fmt_week_start(dt: datetime) -> str:
    return _monday_of(dt).strftime("%m/%d/%y")


def _normalize_week_start(raw: str) -> str:
    """MM/D/YY · M/DD/YY 등을 월요일 기준 MM/DD/YY로 통일."""
    text = (raw or "").strip()
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2})$", text)
    if not m:
        return text[:20]
    year = 2000 + int(m.group(3))
    month = int(m.group(1))
    day = int(m.group(2))
    try:
        dt = datetime(year, month, day)
    except ValueError:
        return f"{month:02d}/{day:02d}/{m.group(3)}"
    return _monday_of(dt).strftime("%m/%d/%y")


def _parse_month_day_year(raw: str) -> datetime | None:
    text = (raw or "").strip()
    m = re.match(r"([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})", text)
    if not m:
        return None
    month = MONTHS.get(m.group(1).lower())
    if month is None:
        return None
    try:
        return datetime(int(m.group(3)), month, int(m.group(2)))
    except ValueError:
        return None


def _empty_release() -> dict:
    return {
        "format": "",
        "release_number": "",
        "release_date": "",
        "horizon_from": "",
        "horizon_to": "",
        "ship_from_code": "",
        "ship_from_name": "",
        "ship_to_code": "",
        "ship_to_address": "",
        "material_issuer": "",
        "parts": 0,
        "lines": [],
    }


def _finalize(meta: dict, lines: list[dict]) -> dict:
    if not lines:
        raise AppError("invalid_file", "PDF에서 주차별 수주 수량을 찾지 못했습니다.")
    parts = {(line["part_number"], line.get("po_number") or "") for line in lines}
    meta["parts"] = len(parts)
    meta["lines"] = lines
    return meta


def parse_material_release_pdf(raw: bytes) -> dict:
    text = _extract_text(raw)
    if "Material Release" not in text and "Part Number" not in text:
        raise AppError("invalid_file", "GM Material Release PDF가 아닙니다.")
    return _parse_material_release_text(text)


def _parse_material_release_text(text: str) -> dict:
    meta = _empty_release()
    meta["format"] = "material_release"

    m = re.search(r"Release Number\s+(\S+)", text)
    if m:
        meta["release_number"] = m.group(1).strip()[:40]
    m = re.search(r"Release Date\s+(\S+)", text)
    if m:
        meta["release_date"] = m.group(1).strip()[:20]
    m = re.search(r"Horizon Date From:\s*(\S+)\s+To:\s*(\S+)", text)
    if m:
        meta["horizon_from"] = m.group(1).strip()[:20]
        meta["horizon_to"] = m.group(2).strip()[:20]
    m = re.search(r"Ship From\s+(\S+)\s+(.+)", text)
    if m:
        meta["ship_from_code"] = m.group(1).strip()[:40]
        meta["ship_from_name"] = m.group(2).strip()[:120]
    m = re.search(r"Ship To\s+(\S+)\s+(.+)", text)
    if m:
        meta["ship_to_code"] = m.group(1).strip()[:40]
        meta["ship_to_address"] = m.group(2).strip()[:200]
    m = re.search(r"Material Issuer\s+(\S+)", text)
    if m:
        meta["material_issuer"] = m.group(1).strip()[:40]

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
                        "week_start": _normalize_week_start(wm.group(1)),
                        "forecast_type": wm.group(3),
                        "qty": int(wm.group(4).replace(",", "")),
                    }
                )
    if current and current["weeks"]:
        parts.append(current)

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
    return _finalize(meta, lines)


def _parse_dmax_delfor_text(text: str) -> dict:
    meta = _empty_release()
    meta["format"] = "dmax_delfor"

    m = re.search(r"Release Number:\s*Function:\s*\n?Delivery schedule\s+(\S+)", text)
    if not m:
        m = re.search(r"Delivery schedule\s+(\d+)\s+Replace", text)
    if m:
        meta["release_number"] = m.group(1).strip()[:40]

    m = re.search(r"Document/message date/time:\s*\n?\s*([A-Za-z]+\s+\d{1,2},\s*\d{4})", text)
    if m:
        dt = _parse_month_day_year(m.group(1))
        if dt:
            meta["release_date"] = _fmt_week_start(dt)

    m = re.search(
        r"Supplier\s+(\S+)\s+(.+?)(?:\n|$)",
        text,
    )
    if m:
        meta["ship_from_code"] = m.group(1).strip()[:40]
        meta["ship_from_name"] = m.group(2).strip()[:120]

    m = re.search(r"Ship to\s+(\S+)\s+(.+?)(?:\n|$)", text, re.IGNORECASE)
    if m:
        meta["ship_to_code"] = m.group(1).strip()[:40]
        meta["ship_to_address"] = m.group(2).strip()[:200]

    m = re.search(r"Planning schedule/material release issuer\s+(\S+)", text)
    if m:
        meta["material_issuer"] = m.group(1).strip()[:40]

    buyer_item = ""
    m = re.search(r"Buyer's item number\s+(\S+)", text)
    if m:
        buyer_item = m.group(1).strip().upper()[:40]

    part_name = ""
    m = re.search(r"Item Description\s+(.+?)(?:\n|$)", text)
    if m:
        part_name = _clean_desc(m.group(1))

    po_number = ""
    m = re.search(r"Contract number\s+(\S+)", text)
    if m:
        po_number = m.group(1).strip()[:40]

    if not buyer_item:
        raise AppError("invalid_file", "DMAX DELFOR에서 Buyer's item number를 찾지 못했습니다.")

    lines: list[dict] = []
    for m in re.finditer(
        r"Discrete quantity\s+([\d,]+)\s+\S+\s+([A-Za-z]+\s+\d{1,2},\s*\d{4})",
        text,
    ):
        qty = int(m.group(1).replace(",", ""))
        dt = _parse_month_day_year(m.group(2))
        if dt is None:
            continue
        lines.append(
            {
                "part_number": buyer_item,
                "part_name": part_name,
                "po_number": po_number,
                "week_start": _fmt_week_start(dt),
                "forecast_type": "Planning",
                "qty": qty,
            }
        )
    return _finalize(meta, lines)


def _map_hengst_part(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    digits = digits.lstrip("0") or "0"
    return HENGST_PART_MAP.get(digits, digits)[:40]


def _parse_hengst_delfor_text(text: str) -> dict:
    meta = _empty_release()
    meta["format"] = "hengst_delfor"

    m = re.search(r"Delivery schedule\s+(\d+)", text)
    if m:
        meta["release_number"] = m.group(1).strip()[:40]

    m = re.search(r"Document/message date/time:\s*\n?\s*([A-Za-z]+\s+\d{1,2},\s*\d{4})", text)
    if m:
        dt = _parse_month_day_year(m.group(1))
        if dt:
            meta["release_date"] = _fmt_week_start(dt)

    m = re.search(r"Seller\s+(\S+)\s*\n(.+?)(?:\n|$)", text)
    if m:
        meta["ship_from_code"] = m.group(1).strip()[:40]
        meta["ship_from_name"] = m.group(2).strip()[:120]

    m = re.search(r"Consignee\s+(\S+)\s+(.+?)(?:\n|$)", text)
    if m:
        meta["ship_to_code"] = m.group(1).strip()[:40]
        meta["ship_to_address"] = m.group(2).strip()[:200]

    # 다중 품번 블록 지원: Item Number 이후 Discrete Quantities 구간
    item_blocks = list(re.finditer(r"Item Number:.*?\n([0-9]+)\s+(\S+)", text))
    if not item_blocks:
        raise AppError("invalid_file", "Hengst DELFOR에서 Item Number를 찾지 못했습니다.")

    aggregated: dict[tuple[str, str, str], dict] = {}
    for index, block in enumerate(item_blocks):
        customer_part = block.group(1)
        part_number = _map_hengst_part(customer_part)
        start = block.end()
        end = item_blocks[index + 1].start() if index + 1 < len(item_blocks) else len(text)
        chunk = text[start:end]

        po_number = ""
        pm = re.search(r"Order number \(purchase\):\s*(\S+)", chunk)
        if pm:
            po_number = pm.group(1).strip()[:40]

        for qm in re.finditer(
            r"Quantity to be delivered\s+([\d,]+(?:\.\d+)?)\s+(?:PCE\s+)?(Firm|Planning)?\s*Discrete\s+"
            r"([A-Za-z]+\s+\d{1,2},\s*\d{4})",
            chunk,
        ):
            qty = int(float(qm.group(1).replace(",", "")))
            forecast = (qm.group(2) or "Firm").strip().title()
            dt = _parse_month_day_year(qm.group(3))
            if dt is None:
                continue
            # Hengst: 납기일 -60일을 주차시작일로 사용
            week_start = _fmt_week_start(dt - timedelta(days=60))
            key = (part_number, week_start, forecast)
            row = aggregated.get(key)
            if row is None:
                aggregated[key] = {
                    "part_number": part_number,
                    "part_name": "",
                    "po_number": po_number,
                    "week_start": week_start,
                    "forecast_type": forecast,
                    "qty": qty,
                }
            else:
                row["qty"] += qty

    lines = sorted(aggregated.values(), key=lambda r: (r["part_number"], r["week_start"]))
    return _finalize(meta, lines)


def parse_edi_sales_pdf(raw: bytes) -> dict:
    """수주등록용 PDF 자동 판별 파서."""
    text = _extract_text(raw)
    upper = text.upper()
    if "HENGST" in upper and ("DELFOR" in upper or "ITEM NUMBER" in upper):
        return _parse_hengst_delfor_text(text)
    if "DMAX" in upper and ("BUYER'S ITEM NUMBER" in upper or "DELIVERY FORECAST" in upper):
        return _parse_dmax_delfor_text(text)
    if "MATERIAL RELEASE" in upper or re.search(r"Part Number\s+\d+", text):
        return _parse_material_release_text(text)
    raise AppError(
        "invalid_file",
        "지원하지 않는 수주 PDF입니다. (GM Material Release / DMAX·Hengst DELFOR)",
    )
