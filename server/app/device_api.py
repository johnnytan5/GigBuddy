import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Response

from . import screen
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
