import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import agreement, jobs, screen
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
    elif body.action != "fall_ok":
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
