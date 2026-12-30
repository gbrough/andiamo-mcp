"""Loads and searches the public event feed. Knows nothing about MCP."""

import json
import time
import urllib.request
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ValidationError

DEFAULT_FEED_URL = "https://gbrough.github.io/andiamo/events.json"
MAX_FEED_BYTES = 5_000_000

Format = Literal["in_person", "online", "hybrid"]


class FeedError(Exception):
    """The feed couldn't be read. The message is safe to show to a user."""


class Event(BaseModel):
    """The only fields that leave the server. Meeting links are deliberately not among them."""

    id: str
    title: str
    description: str
    format: Format
    venue: str
    city: str | None = None
    start: AwareDatetime
    end: AwareDatetime
    capacity: int | None = None
    url: str


def parse_event(raw: dict[str, Any]) -> Event:
    if raw["venue"] == "Online":
        event_format: Format = "online"
    else:
        event_format = "hybrid" if raw.get("virtualUrl") else "in_person"
    allowed = {name: raw.get(name) for name in Event.model_fields if name != "format"}
    return Event(**allowed, format=event_format)


def parse_feed(body: bytes) -> list[Event]:
    """One malformed event is skipped, so it can't take down the whole feed."""
    try:
        raw_events = json.loads(body)["events"]
    except (ValueError, KeyError, TypeError) as error:
        raise FeedError("The Andiamo event feed isn't in the expected format.") from error
    if not isinstance(raw_events, list):
        raise FeedError("The Andiamo event feed isn't in the expected format.")
    events = []
    for raw in raw_events:
        try:
            if raw.get("sample"):  # Placeholder events used while building the site.
                continue
            events.append(parse_event(raw))
        except (ValidationError, KeyError, TypeError, AttributeError):
            continue
    return sorted(events, key=lambda event: event.start)


def search(
    events: list[Event],
    *,
    now: datetime,
    query: str = "",
    city: str = "",
    event_format: Format | None = None,
    limit: int = 10,
) -> list[Event]:
    """Events that haven't ended, soonest first. Every word in the query must match."""
    words = query.casefold().split()
    matches = []
    for event in events:
        if event.end <= now:
            continue
        if city and city.strip().casefold() != (event.city or "").casefold():
            continue
        if event_format and event.format != event_format:
            continue
        text = f"{event.title} {event.description} {event.venue} {event.city or ''}".casefold()
        if all(word in text for word in words):
            matches.append(event)
    return matches[:limit]


def download(url: str) -> bytes:
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            body = response.read(MAX_FEED_BYTES + 1)
    except OSError as error:
        raise FeedError("The Andiamo event feed can't be reached right now.") from error
    if len(body) > MAX_FEED_BYTES:
        raise FeedError("The Andiamo event feed is larger than expected.")
    return body


class FeedClient:
    """Caches the feed briefly, and falls back to the last good copy if a refresh fails."""

    def __init__(
        self,
        url: str = DEFAULT_FEED_URL,
        *,
        ttl_seconds: float = 300,
        fetch: Callable[[str], bytes] = download,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._url = url
        self._ttl = ttl_seconds
        self._fetch = fetch
        self._clock = clock
        self._events: list[Event] | None = None
        self._loaded_at = 0.0

    def events(self) -> list[Event]:
        if self._events is not None and self._clock() - self._loaded_at < self._ttl:
            return self._events
        try:
            self._events = parse_feed(self._fetch(self._url))
        except FeedError:
            if self._events is None:
                raise
        self._loaded_at = self._clock()
        return self._events
