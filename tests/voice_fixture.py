"""Loopback-only extended browser fixture with silent PCM and a mock provider."""
import io,wave,time,json,httpx
from app.voice.vault import parse
from app.voice.provider import Retell
from app.voice.studio import Studio
from tests.test_voice import fixture_report, WORKSPACE
from tests.test_voice_join import gateway_response
import secrets
from app.campaign import Session
from app.main import create_app
from app.core import Settings
from app.voice.monitor import Transcript
from pathlib import Path
import socket,threading,subprocess,uvicorn
def silent(ch=2,seconds=2):
    b=io.BytesIO()
    with wave.open(b,'wb') as f:
        f.setnchannels(ch)
        f.setsampwidth(2)
        f.setframerate(8000)
        f.writeframes(bytes(8000*ch*2*seconds))
    return b.getvalue()
class Chunks(httpx.AsyncByteStream):
    def __init__(self,data): self.data=data
    async def __aiter__(self):
        for i in range(0,len(self.data),4096): yield self.data[i:i+4096]
turns=[dict(role=r,content=s) for r,s in [
 ('agent','This is a fictional AI lunch simulation. How many employees work here?'),
 ('user','We have around eighty employees.'),
 ('user','Correction, fifty-six employees. Usually twenty four people are on site.'),
 ('user','We have a canteen. Why another supplier?'),
 ('agent','Does it cover your later shifts?'),
 ('user','Our canteen closes at three PM. We have late shifts.'),
 ('agent','Where do colleagues on those shifts eat?'),
 ('user','They go to restaurants.'),
 ('agent','Do late shifts happen often?'),
 ('user','No.'),
 ('agent','What do other employees do for lunch?'),
 ('user','They prepare their own food and bring it from home.'),
 ('user',"I'd be interested in trying a tasting."),
 ('agent','When would you like the simulated tasting?'),
 ('user','How about Friday, March fifth at noon Berlin time?'),
 ('agent','A tasting on Friday, March 5th at noon Berlin time. Is that correct?'),
 ('user','Yeah. Exactly.')]]
class Mock:
    def __init__(self):
        self.creates=0
        self.call='call_'+secrets.token_hex(16)
        self.reads=0
        self.audio=silent()
        self.status=200
        self.report=fixture_report(input_guards=1,output_guards=9,duration_ms=238000)
        self.studio=Studio(lambda:WORKSPACE,lambda:('Stored',self.report))
        self.creds=parse(b'agent_fixture\nsynthetic-only-key',self.report.credential)
        self.adapter=Retell(self.creds,httpx.MockTransport(self.reply))
        self.studio.adapter=self.adapter
        self.studio.remaining,self.studio.reviewed=600,self.report.configuration
        self.meta={}
    def reply(self,r):
        if r.url.host=='retellai.s3.us-west-2.amazonaws.com':
            assert r.method=='GET' and 'authorization' not in r.headers
            return httpx.Response(self.status,stream=Chunks(self.audio))
        assert r.url.host=='api.retellai.com'
        if r.method=='POST':
            assert r.url.path=='/v3/create-web-call'
            self.creates+=1
            body=json.loads(r.content)
            assert type(body['agent_version']) is int and body['agent_version']==0
            assert body['agent_override']['agent']['max_call_duration_ms']==238000
            assert body['retell_llm_dynamic_variables']['company']=='Lindenwerk Demo GmbH'
            self.meta=body['metadata']
            return httpx.Response(201,json=gateway_response(self.call))
        assert r.method=='GET' and r.url.path=='/v2/get-call/'+self.call
        self.reads+=1
        return httpx.Response(200,json=dict(call_id=self.call,agent_id='agent_fixture',agent_version=0,call_type='web_call',call_status='ended',duration_ms=2000,metadata=self.meta,transcript_object=turns,call_cost={'combined_cost':0.37},recording_multi_channel_url='https://retellai.s3.us-west-2.amazonaws.com/mock.wav?sig=mock'))
def browser():
    mock=Mock()
    mock.call='call_fixture'
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        settings=Settings(GROWTH_PORT=sock.getsockname()[1])
        app=create_app(settings,voice=mock.studio)
        token=secrets.token_hex(24)
        app.state.access.sessions[token]=Session(workspace=WORKSPACE)
        server=uvicorn.Server(uvicorn.Config(app,access_log=False,log_level='warning',proxy_headers=False))
        thread=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:break
                time.sleep(.05)
            assert server.started
            subprocess.run(['node',str(Path(__file__).with_name('voice_ui.cjs'))],check=True,timeout=85,text=True,
                input=json.dumps(dict(origin=settings.origin,token=token,turns=turns)))
            print('In-process mock creates',mock.creates,'mock reads',mock.reads)
        finally:
            server.should_exit=True
            thread.join(5)
if __name__=='__main__':browser()
