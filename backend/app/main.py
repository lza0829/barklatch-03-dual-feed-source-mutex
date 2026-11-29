from __future__ import annotations
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import PROJECT_NAME
from app.routers import align, boards, feeds, latch, miss, settings, windows, writes
from app.seed import seed_if_empty
from app.services.feedlock import FEED_MUTEX_ARM

seed_if_empty()

app = FastAPI(title=PROJECT_NAME)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
for mod in (boards, feeds, latch, windows, writes, miss, align, settings):
    app.include_router(mod.router, prefix="/api")


@app.get("/api/健康")
def health_check():
    return {"产品": PROJECT_NAME, "状态": "正常", "互斥臂": FEED_MUTEX_ARM}
