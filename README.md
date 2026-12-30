# andiamo-mcp

An [MCP](https://modelcontextprotocol.io) server that lets Claude and other AI assistants find free meetups on [Andiamo](https://github.com/gbrough/andiamo).

> "Any hikes in Portland this weekend?"

It's read-only: it searches Andiamo's public event feed and never signs anyone up.

## Tools

| Tool | What it does |
|---|---|
| `search_events` | Finds upcoming events by words, city, or format (in person, online, hybrid) |
| `get_event` | Gets one event by id |

## Try it

```bash
git clone https://github.com/gbrough/andiamo-mcp.git
cd andiamo-mcp
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
claude mcp add andiamo -- "$PWD/.venv/bin/andiamo-mcp"
```

Set `ANDIAMO_FEED_URL` to use a different feed in the same format.

## Design decisions

**Read-only by design.** An assistant can suggest an event, but the person signs up on Andiamo. A misread request can't change anything.

**Meeting links are removed.** Output is built from a fixed list of allowed fields. A new field in the feed stays private until someone chooses to add it.

**Event text is untrusted.** Hosts write the titles and descriptions, so one could contain instructions aimed at an AI. The server tells the assistant to treat them as information only. That lowers the risk but can't remove it, which is another reason the tools are read-only.

**One bad event doesn't break the rest.** Malformed events are skipped. A feed in the wrong shape is reported as an error rather than as "no events".

**Short outages stay invisible.** The feed is cached for five minutes, and the last good copy is served if a refresh fails. The cost is that results can be out of date during an outage.

**Feed logic is separate from MCP.** `feed.py` knows nothing about MCP, so it can be tested or reused alone. `server.py` only describes the tools.

## Limits

- City matching is by exact name. There's no distance search, because the feed has no coordinates.
- Every search reads the whole feed. That suits hundreds of events; many thousands would need a search API.

## Tests

```bash
.venv/bin/pytest
```

Tests use a fixed clock and a fake feed, so they don't need the network. The server tests go through a real MCP client.

Built with Claude Code.
