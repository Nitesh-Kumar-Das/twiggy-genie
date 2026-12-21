from fastapi import APIRouter, Depends

from app.api.ratelimit import eval_limit
from app.models import EvalTokenIn, TokenOut
from app.services import auth_service

router = APIRouter(prefix="/api/eval")


@router.post("/token", dependencies=[Depends(eval_limit)])
async def eval_token(data: EvalTokenIn) -> TokenOut:
    return TokenOut(token=await auth_service.create_eval_user(data))
