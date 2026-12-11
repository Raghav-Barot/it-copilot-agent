import asyncio
from fastmcp import Client


async def main():
    async with Client("mcp_servers/log_server.py") as client:
        tools = await client.list_tools()
        print("Connected! Discovered MCP tools:")
        for tool in tools:
            print(f"  - {tool.name}: {tool.description}")

        print("\n--- Testing get_log_summary ---")
        summary = await client.call_tool("get_log_summary", {})
        print(summary)

        print("\n--- Testing filter_errors_by_service (ERROR+) ---")
        errors = await client.call_tool("filter_errors_by_service", {"level": "ERROR"})
        print(errors)


if __name__ == "__main__":
    asyncio.run(main())
