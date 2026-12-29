import mimetypes
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.routers.auth import router as auth_router
from app.routers.buyers import router as buyers_router
from app.routers.health import router as health_router
from app.routers.materials import router as materials_router
from app.routers.po_sheet import router as po_sheet_router
from app.routers.products import router as products_router
from app.routers.psi import router as psi_router
from app.routers.requisitions import router as requisitions_router
from app.routers.sales import router as sales_router
from app.routers.smd import router as smd_router
from app.routers.suppliers import router as suppliers_router
from app.routers.trade import router as trade_router

mimetypes.add_type("application/manifest+json", ".webmanifest")

settings = get_settings()
app = FastAPI(title=settings.app_name)
register_exception_handlers(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(buyers_router)
app.include_router(suppliers_router)
app.include_router(trade_router)
app.include_router(products_router)
app.include_router(sales_router)
app.include_router(materials_router)
app.include_router(po_sheet_router)
app.include_router(psi_router)
app.include_router(requisitions_router)
app.include_router(smd_router)
app.mount(
    "/",
    StaticFiles(directory=Path(__file__).resolve().parents[1] / "web", html=True),
    name="web",
)
