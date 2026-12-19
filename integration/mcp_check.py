"""Test an actual stdio client/server pair. Run from the source root."""
import asyncio
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
from scopelock import Gate
from scopelock.bench import prepare,dataset


async def check():
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)/"test.db"
        gate = Gate(path)
        action,names = prepare(gate,dataset()[0])
        token = gate.approve(gate.preview(action,names),"reviewer")
        args = dict(action.data(), ticket=token)
        server = StdioServerParameters(command=sys.executable,args=["-m","scopelock","serve","--db",str(path)])
        async with stdio_client(server) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
                assert [tool.name for tool in tools] == ["commit_simulation"]
                for extra, expected in [({"argument":60000},"BLOCK"),({},"ALLOW"),({},"BLOCK")]:
                    answer=await session.call_tool(tools[0].name,{**args,**extra})
                    assert not answer.isError and answer.structuredContent["decision"]==expected,answer
                assert gate.count()==1
    print("MCP stdio tool isolation, binding, commit and replay verified")


if __name__=="__main__":
    asyncio.run(check())
