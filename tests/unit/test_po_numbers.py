from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.po_sheet import PoNumber
from app.routers.po_sheet import assign_po_numbers, lookup_po_numbers


def _session() -> Session:
    engine = create_engine("sqlite://")
    PoNumber.__table__.create(engine)
    return Session(engine)


def test_po_number_uses_date_and_daily_serial() -> None:
    issued = date(2026, 12, 15)
    start = date(2026, 12, 1)
    end = date(2026, 12, 31)
    with _session() as db:
        first = assign_po_numbers(db, issued, start, end, ["대한오토텍", "대한오토텍", "와이엠_창원"])
        db.commit()
        assert [row["number"] for row in first] == ["20261215001", "20261215002"]
        assert first[0]["created"] is True

        again = assign_po_numbers(db, issued, start, end, ["와이엠_창원", "대한오토텍"])
        db.commit()
        assert [(row["vendor"], row["number"], row["created"]) for row in again] == [
            ("와이엠_창원", "20261215002", False),
            ("대한오토텍", "20261215001", False),
        ]

        other_period = assign_po_numbers(db, issued, start, date(2026, 12, 15), ["대한오토텍"])
        db.commit()
        assert other_period[0]["number"] == "20261215003"

        next_day = assign_po_numbers(db, date(2026, 12, 16), start, end, ["대한오토텍"])
        db.commit()
        assert next_day[0]["number"] == "20261216001"

        before = lookup_po_numbers(db, issued, start, end, ["없는업체"])
        assert before == []
        assert lookup_po_numbers(db, issued, start, end, ["대한오토텍"]) == [
            {"vendor": "대한오토텍", "number": "20261215001"}
        ]
