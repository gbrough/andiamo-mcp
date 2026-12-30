"""Drives the server through a real MCP client, the way an assistant would."""

import asyncio

from mcp import Client
from test_feed import NOW, feed, raw

from andiamo_mcp.feed import FeedClient, FeedError
from andiamo_mcp.server import build_server


def call(tool, arguments, fetch=lambda url: feed(raw("walk"), raw("salem", city="Salem"))):
    async def run():
        async with Client(build_server(FeedClient(fetch=fetch), now=lambda: NOW)) as client:
            return await client.call_tool(tool, arguments)

    return asyncio.run(run())


def test_tools_are_listed_as_read_only():
    async def run():
        async with Client(build_server(FeedClient(fetch=lambda url: feed()))) as client:
            return (await client.list_tools()).tools

    tools = asyncio.run(run())
    assert {tool.name for tool in tools} == {"search_events", "get_event"}
    assert all(tool.annotations.read_only_hint for tool in tools)


def test_search_returns_structured_events():
    result = call("search_events", {"city": "Portland"}).structured_content
    assert [event["id"] for event in result["events"]] == ["walk"]


def test_get_event_found_and_missing():
    assert call("get_event", {"event_id": "salem"}).structured_content["event"]["city"] == "Salem"
    missing = call("get_event", {"event_id": "nope"}).structured_content
    assert missing == {"event": None, "message": "No event has that id."}


def test_rejects_an_out_of_range_limit():
    assert call("search_events", {"limit": 500}).is_error


def test_outage_gives_a_plain_message():
    def down(url):
        raise FeedError("The Andiamo event feed can't be reached right now.")

    result = call("search_events", {}, fetch=down).structured_content
    assert result["events"] == [] and "can't be reached" in result["message"]
