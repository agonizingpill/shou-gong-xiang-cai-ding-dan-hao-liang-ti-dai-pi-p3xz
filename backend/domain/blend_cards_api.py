from fastapi import APIRouter, Depends, HTTPException

from core.auth import actor, allow
from core.audit import record
from core.db import transaction
from core.records import scan
from domain import blend_cards_service as service
from domain.blend_cards_model import blend_cards
from domain.blend_cards_schemas import Allocate, CloseWeighing, Recheck, RecheckEstimate

router = APIRouter()

@router.get('/blend_cards')
def list_blend_cards(user=Depends(actor)):
    with transaction() as conn:
        return scan(conn, blend_cards)


@router.post('/blend_cards/allocate')
def allocate(data: Allocate, user=Depends(actor)):
    allow(user, ('reviewer',))
    with transaction() as conn:
        output = service.allocate(conn, user, data)
        record(conn, user, 'blend_cards.allocate')
        return output


@router.post('/blend_cards/close-weighing')
def close_weighing(data: CloseWeighing, user=Depends(actor)):
    allow(user, ('reviewer',))
    with transaction() as conn:
        output = service.close_weighing(conn, user, data)
        record(conn, user, 'blend_cards.close_weighing')
    if isinstance(output, dict) and 'blocked' in output:
        # 复查拦下的说明须落库后再回错，前端据此显示暂停原因。
        raise HTTPException(409, detail=output['blocked'])
    return output


@router.post('/blend_cards/recheck-estimate')
def recheck_estimate(data: RecheckEstimate, user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    with transaction() as conn:
        output = service.recheck_estimate(conn, user, data)
        record(conn, user, 'blend_cards.recheck_estimate')
        return output


@router.post('/blend_cards/recheck')
def recheck(data: Recheck, user=Depends(actor)):
    allow(user, ('reviewer',))
    with transaction() as conn:
        output = service.recheck(conn, user, data)
        record(conn, user, 'blend_cards.recheck')
    if not output['released']:
        raise HTTPException(409, detail=output['status'])
    return output['card']
