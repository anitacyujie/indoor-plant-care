from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse

from app.access import require_session, router as access_router
from app.growing_media.router import router as growing_media_router
from app.pots.router import router as pots_router
from app.products.router import router as products_router
from app.taxa.loader import get_taxa


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_taxa()  # fail fast at startup if taxa.json breaks any rule
    yield


app = FastAPI(title="Plant Care API", lifespan=lifespan)
app.include_router(access_router)
app.include_router(products_router, dependencies=[Depends(require_session)])
app.include_router(growing_media_router, dependencies=[Depends(require_session)])
app.include_router(pots_router, dependencies=[Depends(require_session)])


@app.get("/", include_in_schema=False)
def catalogue() -> FileResponse:
    return FileResponse(Path(__file__).with_name("catalogue.html"), headers={"Cache-Control": "no-store"})


@app.get("/health")
def health():
    return {"status": "ok"}
