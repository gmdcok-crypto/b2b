from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.po_sheet import PoNumber, PoSheetLine, PoVendor
from app.routers.po_sheet import PoVendorBody, save_po_vendors


def _session() -> Session:
    engine = create_engine("sqlite://")
    PoVendor.__table__.create(engine)
    PoSheetLine.__table__.create(engine)
    PoNumber.__table__.create(engine)
    return Session(engine)


def test_vendor_rename_updates_items_and_delete_removes_them() -> None:
    with _session() as db:
        vendor = PoVendor(name="대한오토텍", sort_order=1)
        db.add(vendor)
        db.add(PoSheetLine(vendor="대한오토텍", item_code="40009429-2", item_name="RIVET", sort_order=1))
        db.commit()
        saved = save_po_vendors(db, [PoVendorBody(id=vendor.id, name="대한오토텍(주)", sort=1)], [])
        db.commit()
        assert [row.name for row in saved] == ["대한오토텍(주)"]
        line = db.scalar(select(PoSheetLine))
        assert line is not None
        assert line.vendor == "대한오토텍(주)"

        save_po_vendors(db, [], [vendor.id])
        db.commit()
        assert db.scalars(select(PoVendor)).all() == []
        assert db.scalars(select(PoSheetLine)).all() == []


def test_vendor_name_must_be_unique() -> None:
    with _session() as db:
        db.add(PoVendor(name="태양금속", sort_order=1))
        db.commit()
        try:
            save_po_vendors(db, [PoVendorBody(name="태양금속", sort=2)], [])
            db.commit()
        except AppError as exc:
            assert exc.code == "duplicate_vendor"
        else:
            raise AssertionError("duplicate vendor was accepted")
