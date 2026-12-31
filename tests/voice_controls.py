"""Additional staging controls. No actual user credentials or external network requests."""
from hashlib import sha256
import json,time,asyncio,io,tempfile,contextlib,wave,httpx
from pathlib import Path
from unittest.mock import patch,AsyncMock
from uuid import uuid4
from .voice_fixture import Mock,silent,WORKSPACE,Session,Settings,create_app
from app.voice import live
from app.voice.studio import checks,operator,cached,Approval,Consent
from app.voice.monitor import Transcript
from app.voice.ledger import Ledger,VoiceError
from app.voice.archive import Archive
from app.voice.provider import HostedRetell
from app.core import Problem
findings={}
def ok(k,test):
    assert test,k
    findings[k]='PASS'
def gate():
    m=Mock()
    with contextlib.ExitStack() as stack:
        for i in [patch.object(live,'operator',return_value=WORKSPACE),patch.object(live,'cached',return_value=('Stored',m.report)),
                  patch.object(live,'unlock',return_value=m.creds),patch.object(live,'PHRASE','fixture'),patch.object(live,'HostedRetell',return_value=HostedRetell(m.creds,m.report,transport=m.adapter.transport)),
                  patch.object(Ledger,'balance',return_value=(600,1560000)),patch('sys.stdin.isatty',return_value=True),patch('sys.stdout.isatty',return_value=True),patch('builtins.print')]:
            stack.enter_context(i)
        for replies in [['no'],['CONFIRMED','99'],['CONFIRMED','100','wrong']]:
            with patch('builtins.input',side_effect=replies):
                try:live.prepare()
                except VoiceError:continue
                raise AssertionError('unsafe launch')
        ok('invalid approvals and 99c rejected',True)
        start=time.monotonic()
        with patch('builtins.input',side_effect=['CONFIRMED','100','fixture']):
            s=live.prepare()
        ok('100c threshold, 900s window',s.remaining==100 and start+900<=s.deadline<=time.monotonic()+900 and s.enabled(m.report))
        s.deadline=time.monotonic()-1
        ok('expired launcher disabled',not s.enabled(m.report))
    return m,s
async def controls(folder):
    m,s=gate()
    session=Session(workspace=WORKSPACE)
    s.workspace=lambda:WORKSPACE
    s.snapshot=lambda:('Stored',m.report)
    s.archive_factory=lambda *a:Archive(*a,folder=folder)
    s.ledger_factory=lambda ws,run:Ledger(ws,run,True)
    # Use a unique staging workspace even if a fixture is run twice.
    s.adapter.recheck=AsyncMock()
    def consent():
        t=s.review(session,Approval(scenario="lindenwerk-v2",revision=session.campaign.revision,persona='Office Manager',approved=True))
        return Consent(review=t['review'],microphone=True,hosted=True,recording=True)
    c=consent()
    async def blocked(c,code):
        try:await s.start(session,c)
        except Problem as e:return e.status==code if hasattr(e,'status') else True
        return False
    ok('expired start denied',await blocked(c,403) and not m.creates)
    s.deadline=time.monotonic()+120
    s.remaining=600
    join=await s.start(session,c)
    ok('temporary response only',join['transport']=='gateway' and 'agent_id' not in join and 'synthetic-only-key' not in str(join))
    t=Transcript()
    for typ,word in [('snapshot','one'),('updated','two'),('snapshot','old')]:
        t.apply(dict(type='transcript_'+typ,transcripts=[dict(role='user',id='user_0',content=word,time_sec=1)]),m.creds)
    t.apply(dict(type='call_ended'),m.creds)
    ok('monitor update, stale snapshot, end',t.status=='ended' and t.items['user_0']['content']=='two')
    item=s.reviews[c.review]
    result=await s.adapter.result(m.report,item.call_id)
    with patch.object(s.adapter,'result',AsyncMock(return_value=result.model_copy(update={'cents':None}))):
        try:await s.finish(session,c.review)
        except Problem:pass
        else:raise AssertionError()
    ok('unknown charges held across restart',Ledger(WORKSPACE,session.campaign.run,True).pending()==c.review and await blocked(c,409))
    final=await s.finish(session,c.review)
    ok('no business effect',not final['qualified'] and final['booking']=='none' and final['review_state']=='requires_human_review')
    ok('one-use after settlement',await blocked(consent(),403) and m.creates==1)
    app=create_app(voice=s)
    cookie=uuid4().hex
    app.state.access.sessions[cookie]=session
    path='/api/v1/voice/recording'
    transport=httpx.ASGITransport(app=app,client=('127.0.0.1',9000))
    async with httpx.AsyncClient(transport=transport,base_url=Settings().origin) as client:
        async def post():
            return await client.post(path,json={'review':c.review},headers={'origin':Settings().origin,'x-csrf-token':session.csrf})
        ok('anonymous recording denied',(await post()).status_code==401)
        client.cookies.set('growth_session',cookie)
        session.workspace=str(uuid4())
        ok('foreign workspace denied',(await post()).status_code==403)
        session.workspace=WORKSPACE
        old=session.campaign
        session.campaign=old.model_copy(update={'run':uuid4().hex})
        ok('foreign campaign denied',(await post()).status_code==403)
        session.campaign=old
        other=Session(workspace=WORKSPACE)
        other.campaign=old
        app.state.access.sessions[cookie]=other
        ok('other session denied',(await post()).status_code==403)
        app.state.access.sessions[cookie]=session
        m.status=403
        before=m.reads
        ok('expired media denied',(await post()).status_code==503 and not item.archive.recording.exists())
        m.status=200
        for label,content in [('corrupt',b'bad'),('empty',b''),('truncated',silent()[:-10]),('mono',silent(1)),('duration',silent(2,5))]:
            m.audio=content
            r=await post()
            ok(label+' denied',r.status_code==503 and 'sig=' not in r.text and not item.archive.recording.exists())
        m.audio=silent()
        r=await post()
        ok('signed refetch, stereo, no-store',r.status_code==200 and r.content==m.audio and r.headers['cache-control']=='no-store' and m.reads-before==7)
        ok('encrypted cache',item.archive.recording.read_bytes()!=m.audio and item.archive.read_audio()==m.audio)
        before=m.reads
        ok('local replay',(await post()).content==m.audio and m.reads==before)
        # Simulate the non-network archive launcher with a synthetic, settled record.
        from app.voice.vault import dpapi
        from app.voice.archive import write_private
        original=dpapi(item.archive.notes.read_bytes())
        payload=json.loads(original)
        payload['outcome']['origin']='live'
        payload['outcome']['evidence']['employees']=None
        write_private(item.archive.notes,json.dumps(payload).encode())
        saved_bytes=item.archive.notes.read_bytes()
        with contextlib.ExitStack() as stack:
            for ctx in (patch.object(live,'operator',return_value=WORKSPACE),patch.object(live,'VAULT',folder),
                        patch.object(live,'Ledger',side_effect=lambda w,r:Ledger(w,r,True)),
                        patch.object(live,'Archive',side_effect=lambda *a:Archive(*a,folder=folder)),
                        patch('sys.stdin.isatty',return_value=True),patch('sys.stdout.isatty',return_value=True),
                        patch('builtins.print')):
                stack.enter_context(ctx)
            saved=live.saved_studio()
        saved.workspace=lambda:WORKSPACE
        saved.snapshot=lambda:('Stored',m.report)
        code=saved.saved_grant[0]
        for borrower,attempt in ((Session(workspace=str(uuid4())),code),(session,'0'*24)):
            try:saved.claim_saved(borrower,attempt)
            except Problem as exc:assert exc.status==403
            else:raise AssertionError('unauthorized replay')
        token=saved.claim_saved(session,code)['review']
        try:saved.claim_saved(session,code)
        except Problem as exc:assert exc.status==403
        else:raise AssertionError('duplicate grant')
        output=await saved.finish(session,token)
        ok('saved review recomputes facts without modifying source',output['evidence']['employees']==56
           and saved.adapter is None and not saved.status(session)['live_enabled']
           and saved.status(session)['live_verified'] and saved.status(session)['resume']==token
           and not saved.status(other)['resume'] and item.archive.notes.read_bytes()==saved_bytes)
        try:await saved.finish(other,token)
        except Problem as exc:assert exc.status==403
        else:raise AssertionError('other session accessed archive')
        write_private(item.archive.notes,original)
        item.archive.recording.write_bytes(b'broken')
        ok('damaged local media denied',(await post()).status_code==503)
        item.discard()
        ok('withdrawal removes local media and notes',not item.archive.recording.exists() and not item.archive.notes.exists() and (await post()).status_code==404)
    print(json.dumps(findings))

async def inspect(folder):
    ws,run,key=uuid4().hex,uuid4().hex,uuid4().hex
    m=Mock()
    call_id='call_'+uuid4().hex
    def reply(req):
        assert req.method=='GET' and req.url.path=='/v2/get-call/'+call_id
        m.reads+=1
        return httpx.Response(200,json=dict(call_id=call_id,agent_id='agent_fixture',agent_version=0,
          call_type='web_call',call_status='ended',duration_ms=2000,metadata=m.meta,call_cost={'combined_cost':0.37}))
    d=Ledger(ws,run,True)
    ar=Archive(ws,run,key,folder)
    ar.checkpoint()
    d.reserve(key,600,dict(version=0,credential=m.report.credential),238000)
    async def execute():
        with contextlib.ExitStack() as stack:
            for i in [patch.object(live,'operator',return_value=ws),patch.object(live,'cached',return_value=('Stored',m.report)),
                    patch.object(live,'unlock',return_value=m.creds),patch.object(live,'VAULT',folder),
                    patch.object(live,'Ledger',side_effect=lambda a,b:Ledger(a,b,True)),
                    patch.object(live,'Archive',side_effect=lambda *a:Archive(*a,folder=folder)),
                    patch.object(live,'HostedRetell',side_effect=lambda *a:HostedRetell(*a,transport=httpx.MockTransport(reply))),
                    patch('sys.stdin.isatty',return_value=True),patch('getpass.getpass',return_value=call_id),
                    patch('builtins.input',side_effect=['RECOVER','']),patch('builtins.print')]:
                stack.enter_context(i)
            await live.recover()
    try:await execute()
    except VoiceError as e:assert str(e)=='wrong_call'
    else:raise AssertionError()
    assert d.pending()==key and not d.get(key)['call_id'] and d.remaining()==0
    m.meta={'simulation_ref':sha256(key.encode()).hexdigest()}
    await execute()
    assert d.pending() is None and d.balance()==(599,1558000) and not ar.recording.exists() and not ar.notes.exists()
    ar.require_consent()  # A cost-only reconciliation is not consent withdrawal.
    try:await execute()
    except VoiceError as e:assert str(e)=='no_outstanding_reservation'
    else:raise AssertionError()
    assert m.creates==0 and m.reads==2
    print('PASS: wrong receipt blocked and held, correct receipt reconciled once for cost only, subsequent recovery blocked. 2 mock reads, zero creates.')

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as d:
        asyncio.run(controls(Path(d)))
        asyncio.run(inspect(Path(d)))
