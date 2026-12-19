"""Optional local MCP adapter. One synthetic identity per stdio session."""
from .engine import Action


def build(gate):
    from mcp.server.fastmcp import FastMCP
    mcp = FastMCP("SCOPELOCK lab")

    @mcp.tool()
    def commit_simulation(ticket: str, tenant: str, operation: str,
                          resource: str, argument: int | str) -> dict[str, str]:
        """Consume a host-approved ticket for the synthetic planner. No external action."""
        return gate.execute(ticket,Action(tenant,operation,resource,argument),["planner"])

    return mcp
