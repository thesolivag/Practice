"""Authenticated manual-watch controls shared by Telegram, browser and extension."""
from fastapi import APIRouter, Body, Depends, HTTPException, Query
import db
from slk import user_alerts


def router(require_user):
    routes=APIRouter()
    @routes.get('/api/alerts/schema')
    def alert_schema(user=Depends(require_user)):
        return user_alerts.schema()
    @routes.get('/api/alerts/quote')
    def alert_quote(pair:str,user=Depends(require_user)):
        import alert_quotes
        try:return alert_quotes.preview(pair)
        except ValueError as exc:raise HTTPException(422,str(exc)) from None
    @routes.get('/api/alerts')
    def list_alerts(limit:int|None=Query(None,ge=1,le=50),before:int|None=Query(None,ge=1),
                    pair:str|None=Query(None,min_length=1,max_length=32),status:str|None=Query(None),
                    user=Depends(require_user)):
        try:
            with user_alerts.Repository(db) as repo:
                if all(value is None for value in (limit,before,pair,status)):
                    return repo.list(user['id'])
                return repo.list_page(user['id'],limit or 20,before,pair,status)
        except ValueError as exc:raise HTTPException(422,str(exc)) from None
        except Exception:raise HTTPException(503,'Alert storage unavailable') from None
    @routes.patch('/api/alerts/{alert_id}')
    def update_alert_level(alert_id:int,body:dict=Body(...),user=Depends(require_user)):
        if set(body)!={'level'}:
            raise HTTPException(422,'Provide only the alert level')
        level=body.get('level')
        import math
        if isinstance(level,bool) or not isinstance(level,(int,float)) or not math.isfinite(level) or level<=0:
            raise HTTPException(422,'Price must be a positive finite number')
        try:
            with user_alerts.Repository(db) as repo:result=repo.update_level(user['id'],alert_id,level)
        except ValueError as exc:raise HTTPException(409,str(exc)) from None
        except Exception:raise HTTPException(503,'Alert storage unavailable; update not confirmed') from None
        if result is None:raise HTTPException(404,'Alert not found')
        return result
    @routes.post('/api/alerts')
    def create_alert(body:dict=Body(...),user=Depends(require_user)):
        try:
            data=user_alerts.validate(body)
            with user_alerts.Repository(db) as repo:return repo.create(user['id'],data)
        except ValueError as exc:raise HTTPException(422,str(exc)) from None
        except Exception:raise HTTPException(503,'Alert storage unavailable; save not confirmed') from None
    @routes.post('/api/alerts/{alert_id}/cancel')
    def cancel_alert(alert_id:int,user=Depends(require_user)):
        try:
            with user_alerts.Repository(db) as repo:result=repo.cancel(user['id'],alert_id)
        except ValueError as exc:raise HTTPException(409,str(exc)) from None
        except Exception:raise HTTPException(503,'Alert storage unavailable') from None
        if result is None:raise HTTPException(404,'Alert not found')
        return {'ok':True,'id':alert_id}
    def change_paused(alert_id, user, paused):
        try:
            with user_alerts.Repository(db) as repo:result=repo.set_paused(user['id'],alert_id,paused)
        except ValueError as exc:raise HTTPException(409,str(exc)) from None
        except Exception:raise HTTPException(503,'Alert storage unavailable') from None
        if result is None:raise HTTPException(404,'Alert not found')
        return {'ok':True,'id':alert_id}
    @routes.post('/api/alerts/{alert_id}/pause')
    def pause_alert(alert_id:int,user=Depends(require_user)):
        return change_paused(alert_id,user,True)
    @routes.post('/api/alerts/{alert_id}/resume')
    def resume_alert(alert_id:int,user=Depends(require_user)):
        return change_paused(alert_id,user,False)
    return routes

