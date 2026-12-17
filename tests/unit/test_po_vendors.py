from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.po_sheet import PoNumber, PoSheetLine, PoVendor
from app.models.supplier import Supplier
from app.routers.po_sheet import PoVendorBody, save_po_vendors


def _session() -> Session:
    engine = create_engine("sqlite://")
    Supplier.__table__.create(engine)
    PoVendor.__table__.create(engine)
    PoSheetLine.__table__.create(engine)
    PoNumber.__table__.create(engine)
    return Session(engine)


def test_vendor_add_uses_supplier_and_delete_removes_items() -> None:
    with _session() as db:
        db.add(Supplier(code="AT", name="대한오토텍", use_status="사용"))
        db.commit()
        saved = save_po_vendors(db, [PoVendorBody(code="at", name="다른이름", sort=1)], [])
        db.commit()
        supplier = db.scalar(select(Supplier).where(Supplier.code == "AT"))
        assert supplier is not None
        assert [(row.supplier_id, row.code, row.name) for row in saved] == [(supplier.id, "AT", "대한오토텍")]
        db.add(PoSheetLine(vendor="대한오토텍", item_code="40009429-2", item_name="RIVET", sort_order=1))
        db.commit()

        save_po_vendors(db, [], [saved[0].id])
        db.commit()
        assert db.scalars(select(PoVendor)).all() == []
        assert db.scalars(select(PoSheetLine)).all() == []


def test_vendor_name_must_be_unique() -> None:
    with _session() as db:
        db.add(Supplier(code="TY", name="태양금속", use_status="사용"))
        db.add(PoVendor(code="TY", name="태양금속", sort_order=1))
        db.commit()
        try:
            save_po_vendors(db, [PoVendorBody(code="TY", sort=2)], [])
            db.commit()
        except AppError as exc:
            assert exc.code == "duplicate_vendor"
        else:
            raise AssertionError("duplicate vendor was accepted")


def test_vendor_follows_supplier_rename() -> None:
    with _session() as db:
        supplier = Supplier(code="AT", name="대한오토텍", use_status="사용")
        db.add(supplier)
        db.commit()
        saved = save_po_vendors(db, [PoVendorBody(code="AT", sort=1)], [])
        db.add(PoSheetLine(vendor="대한오토텍", item_code="40009429-2", item_name="RIVET", sort_order=1))
        db.commit()
        supplier.name = "대한오토텍(주)"
        db.commit()
        again = save_po_vendors(db, [PoVendorBody(id=saved[0].id, code="AT", name="대한오토텍", sort=1)], [])
        db.commit()
        assert again[0].name == "대한오토텍(주)"
        assert again[0].code == "AT"
        line = db.scalar(select(PoSheetLine))
        assert line is not None and line.vendor == "대한오토텍(주)"


def test_vendor_must_be_an_active_supplier() -> None:
    with _session() as db:
        db.add(Supplier(code="STOP", name="중지업체", use_status="중지"))
        db.commit()
        try:
            save_po_vendors(db, [PoVendorBody(code="STOP", sort=1)], [])
            db.commit()
        except AppError as exc:
            assert exc.code == "unknown_vendor"
        else:
            raise AssertionError("stopped supplier was accepted")
