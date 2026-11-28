import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import agreement, convoai, fall, jobs, photos, screen
from .db import get_db
from .config import get_settings


def require_device_key(x_device_key: str = Header(default="")) -> None:
    expected = get_settings().device_key
    if not expected or not secrets.compare_digest(x_device_key, expected):
        raise HTTPException(status_code=401, detail="bad device key")


router = APIRouter(prefix="/device/{device_id}", dependencies=[Depends(require_device_key)])


@router.get("/screen")
def get_screen(device_id: str, since: int = 0):
    view = screen.get(device_id)
    if view["version"] <= since:
        return Response(status_code=204)
    return view


class Action(BaseModel):
    action: str
    ref: str = ""


class Signature(BaseModel):
    strokes: list = []


@router.post("/action", status_code=204)
def post_action(device_id: str, body: Action):
    if body.action in ("approve", "reject"):
        try:
            jobs.resolve_approval(device_id, body.ref, body.action == "approve")
        except jobs.NoOpenJob:
            raise HTTPException(status_code=409, detail=jobs.NO_JOB)
    elif body.action == "fall_ok":
        fall.cancel(device_id)
    else:
        raise HTTPException(status_code=400, detail="unknown action")
    return Response(status_code=204)


@router.post("/agreement/{agreement_id}/sign")
def post_sign(device_id: str, agreement_id: str, body: Signature):
    try:
        return {"url": agreement.sign(device_id, agreement_id, body.strokes)}
    except agreement.NotFound:
        raise HTTPException(status_code=404, detail="no such agreement")
    except agreement.EmptySignature as e:
        raise HTTPException(status_code=400, detail=str(e))
    except agreement.AlreadySigned as e:
        return JSONResponse(status_code=409, content={"url": e.url})


def _save_transcript(device_id: str, contents: list[dict]) -> None:
    try:
        job = jobs.open_job(device_id)
    except jobs.NoOpenJob:
        return
    if job["consent"] != 1:
        return
    get_db().executemany(
        "INSERT INTO transcripts(job_id, role, content) VALUES(?,?,?)",
        [(job["id"], str(c.get("role", "")), str(c.get("content", ""))) for c in contents if c.get("content")],
    )


@router.post("/session/start")
async def session_start(device_id: str):
    s = get_settings()
    await convoai.end_session(s, device_id)
    try:
        return await convoai.join(s, device_id)
    except convoai.ConvoAIError as e:
        raise HTTPException(status_code=502, detail=e.detail)


@router.post("/session/stop", status_code=204)
async def session_stop(device_id: str):
    await convoai.end_session(get_settings(), device_id, lambda c: _save_transcript(device_id, c))
    return Response(status_code=204)


@router.post("/fall", status_code=202)
async def post_fall(device_id: str):
    await fall.report_fall(device_id)
    return Response(status_code=202)


@router.post("/photo")
async def post_photo(device_id: str, request: Request, ref: str | None = None):
    body = await request.body()
    try:
        return {"photo_id": photos.save_upload(device_id, body, ref)}
    except jobs.NoOpenJob:
        raise HTTPException(status_code=409, detail=jobs.NO_JOB)
    except photos.AlreadyUploaded:
        raise HTTPException(status_code=409, detail="photo already uploaded")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
