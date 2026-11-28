from fastapi import FastAPI

from . import device_api, public_api

app = FastAPI(title="GigBuddy")
app.include_router(device_api.router)
app.include_router(public_api.router)


@app.get("/health")
def health():
    return {"ok": True}
