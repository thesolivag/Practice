"""Start the existing Actions alignment worker after a private scan request."""
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request

_lock=threading.Lock()
_last=0.0
log=logging.getLogger('slk.alignment')


def dispatch(token,opener=None):
    repo=os.environ.get('GH_REPO','thesolivag/Practice')
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo):return False
    base='https://api.github.com/repos/'+repo+'/actions/workflows/kk-alignment-reports.yml/'
    headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json',
             'X-GitHub-Api-Version':'2022-11-28','User-Agent':'slk-alignment'}
    open_url=opener or urllib.request.urlopen
    try:
        req=urllib.request.Request(base+'runs?per_page=10',headers=headers)
        with open_url(req,timeout=15) as response:runs=json.load(response).get('workflow_runs',[])
        if any(r.get('status') in ('queued','pending','in_progress','waiting','requested') for r in runs):return True
        req=urllib.request.Request(base+'dispatches',data=json.dumps({'ref':'main'}).encode(),
                                   headers={**headers,'Content-Type':'application/json'},method='POST')
        with open_url(req,timeout=15) as response:return response.status==204
    except Exception as exc:
        # URLs, headers and provider bodies can carry credentials; log only the class.
        log.warning('Alignment refresh dispatch failed: %s',type(exc).__name__)
        return False


def queue_refresh():
    token=os.environ.get('GH_DISPATCH_TOKEN','')
    if not token:return False
    global _last
    with _lock:
        now=time.monotonic()
        if now-_last<55:return False
        _last=now
    threading.Thread(target=dispatch,args=(token,),daemon=True).start()
    return True
