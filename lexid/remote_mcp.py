"""Bounded stateless remote QA MCP: generic numeric metadata only.

No files, credentials, model binaries, outbound requests, or persistence.
Public preview transport; do not submit confidential motion or assets.
"""
import json
import os
import time
import uvicorn
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse
from lexid.tracking import associate
from lexid.rigmap import candidate_map

server=FastMCP("LEXID MOV2RIG QA",stateless_http=True,json_response=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True,
        allowed_hosts=["127.0.0.1:*","localhost:*","lexid-mov2rig-qa.onrender.com"],
        allowed_origins=["http://127.0.0.1:*","http://localhost:*","https://lexid-mov2rig-qa.onrender.com","https://chatgpt.com","https://chat.openai.com"]))

@server.tool()
def check_mobile_budget(triangles:int,bytes:int)->dict:
    """Check numeric geometry budget; this never approves production."""
    if type(triangles) is not int or type(bytes) is not int or not 0<=triangles<=100_000_000 or not 0<=bytes<=10_000_000_000:
        raise ValueError("bounded nonnegative integer counts required")
    return {"triangles":triangles,"bytes":bytes,"triangle_budget_pass":triangles<=150000,
            "size_budget_pass":bytes<=45*1024**2,"release_ready":False,
            "note":"Visual, skin, device, and rights QA required."}

@server.tool()
def review_bones(preset:str,bones:list[str])->dict:
    """Review a generic short list of bone names, not user assets."""
    if len(bones)>256 or any(not isinstance(v,str) or len(v)>128 for v in bones):
        raise ValueError("maximum 256 short bone names")
    return candidate_map(preset,bones)

@server.tool()
def review_detections(frames:list,people:int)->dict:
    """Review small generic detection coordinates; no file uploads."""
    if len(frames)>180:
        raise ValueError("maximum 180 frames on remote preview")
    return associate(frames,people)

@server.custom_route("/healthz",methods=["GET"])
async def health(request):
    return JSONResponse({"status":"ok","service":"mov2rig-qa","transport":"streamable-http","private_files":False})

class Guard:
    """Bound incoming POSTs and global preview traffic; no payload logging."""
    def __init__(self,app):
        self.app=app;self.window=0.;self.count=0
    async def __call__(self,scope,receive,send):
        if scope["type"]!="http" or scope.get("path")=="/healthz":
            return await self.app(scope,receive,send)
        now=time.monotonic()
        if now-self.window>=60:
            self.window=now;self.count=0
        self.count+=1
        async def reject(status,message):
            await JSONResponse({"error":message},status_code=status)(scope,receive,send)
        if self.count>90:return await reject(429,"preview rate limit")
        if scope.get("method")=="POST":
            chunks=[];size=0
            while True:
                event=await receive()
                if event["type"]=="http.disconnect":return
                body=event.get("body",b"");size+=len(body)
                if size>65536:return await reject(413,"maximum 64 KiB")
                chunks.append(body)
                if not event.get("more_body",False):break
            delivered=False
            async def bounded():
                nonlocal delivered
                if not delivered:
                    delivered=True;return {"type":"http.request","body":b"".join(chunks),"more_body":False}
                return await receive()
            return await self.app(scope,bounded,send)
        return await self.app(scope,receive,send)

app=Guard(server.streamable_http_app())

if __name__=="__main__":
    uvicorn.run(app,host="0.0.0.0",port=int(os.environ.get("PORT","8000")),access_log=False)
