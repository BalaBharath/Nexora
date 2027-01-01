"""Read-only current currency exposure for the live-paper portfolio."""
from fastapi import APIRouter, HTTPException

from ..services.paper_currency_exposure import currency_exposure_snapshot

router = APIRouter(prefix="/api/risk/currency-exposure", tags=["Paper currency exposure"])


@router.get("")
def get_currency_exposure():
    try:
        return currency_exposure_snapshot()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)[:1000]) from exc
