"""Exercise the real local MCP protocol using the Python SDK client."""
import asyncio
import json
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def run():
    async with stdio_client(StdioServerParameters(command=sys.executable,args=["-m","lexid.mcp_server"])) as (reader,writer):
        async with ClientSession(reader,writer) as session:
            await session.initialize()
            names={tool.name for tool in (await session.list_tools()).tools}
            assert {"review_detections","review_bones"}<=names,names
            result=await session.call_tool("review_detections",{"frames":[[[10,20,100]],[[12,20,100]]],"people":1})
            assert not result.isError,result
            data=getattr(result,"structuredContent",None) or json.loads(result.content[0].text)
            if "result" in data:data=data["result"]
            assert data["anchors"]["A"]==[[0,10,20,100],[1,12,20,100]],data
            assert data["review_required"] is False,data
            print("MCP stdio initialize/list/call succeeded")
if __name__=="__main__":
    asyncio.run(asyncio.wait_for(run(),timeout=30))
