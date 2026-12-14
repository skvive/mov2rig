"""Actual streamable HTTP initialization, discovery and read-only tool call."""
import json
import os
import subprocess
import sys
import time
import httpx

def smoke(base):
    with httpx.Client(timeout=15,follow_redirects=True) as c:
        for _ in range(30):
            try:
                health=c.get(base+"/healthz")
                if health.status_code==200:break
            except httpx.HTTPError:pass
            time.sleep(.5)
        else:raise RuntimeError("health unavailable")
        assert health.json()["private_files"] is False
        headers={"Accept":"application/json, text/event-stream","Content-Type":"application/json"}
        def rpc(method,params=None,id=1):
            payload={"jsonrpc":"2.0","method":method}
            if id is not None:payload["id"]=id
            if params is not None:payload["params"]=params
            res=c.post(base+"/mcp",headers=headers,json=payload)
            res.raise_for_status()
            if id is None:return None
            data=res.json();assert "error" not in data,data
            return data["result"]
        init=rpc("initialize",{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"qa-ci","version":"1"}})
        headers["MCP-Protocol-Version"]=init["protocolVersion"]
        rpc("notifications/initialized",id=None)
        names={x["name"] for x in rpc("tools/list")["tools"]}
        assert {"review_bones","review_detections","check_mobile_budget"}<=names,names
        out=rpc("tools/call",{"name":"check_mobile_budget","arguments":{"triangles":145499,"bytes":16000000}})
        assert not out.get("isError"),out
        value=out.get("structuredContent") or json.loads(out["content"][0]["text"])
        if "result" in value:value=value["result"]
        assert value["triangle_budget_pass"] and value["size_budget_pass"] and not value["release_ready"],value
        res=c.post(base+"/mcp",headers=headers,content=b"x"*65537)
        assert res.status_code==413,res.status_code
        print(json.dumps({"transport":"streamable-http","tools":sorted(names),"budget":value,"oversize_rejected":True}))

if __name__=="__main__":
    if len(sys.argv)>1:smoke(sys.argv[1].rstrip("/"))
    else:
        proc=subprocess.Popen([sys.executable,"-m","lexid.remote_mcp"],env=dict(os.environ,PORT="8765"))
        try:smoke("http://127.0.0.1:8765")
        finally:proc.terminate();proc.wait(timeout=15)
