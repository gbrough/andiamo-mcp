import json
from datetime import UTC, datetime

import pytest

from andiamo_mcp.feed import FeedClient, FeedError, parse_feed, search

NOW = datetime(2027, 1, 5, tzinfo=UTC)


def raw(event_id, **changes):
    return {
        "id": event_id,
        "title": "Trail walk",
        "description": "An easy loop.",
        "venue": "Riverside Park",
        "city": "Portland",
        "start": "2027-01-09T09:30:00-08:00",
        "end": "2027-01-09T11:30:00-08:00",
        "url": f"https://example.com/events/{event_id}/",
    } | changes


def feed(*events):
    return json.dumps({"events": list(events)}).encode()


def ids(events):
    return [event.id for event in events]


def test_sorts_by_start_and_works_out_format():
    events = parse_feed(
        feed(
            raw("late", start="2027-01-10T09:30:00-08:00", end="2027-01-10T10:30:00-08:00"),
            raw("online", venue="Online", virtualUrl="https://meet.example.com/a"),
            raw("both", virtualUrl="https://meet.example.com/b"),
        )
    )
    assert ids(events) == ["online", "both", "late"]
    assert [event.format for event in events] == ["online", "hybrid", "in_person"]


def test_meeting_links_never_leave_the_parser():
    [event] = parse_feed(feed(raw("a", virtualUrl="https://meet.example.com/secret")))
    assert "secret" not in event.model_dump_json()


@pytest.mark.parametrize(
    "bad",
    [{"id": "x"}, "text", None, raw("x", start="soon"), raw("x", start="2027-01-09T09:30:00")],
)
def test_skips_a_malformed_event_and_keeps_the_rest(bad):
    assert ids(parse_feed(feed(bad, raw("good")))) == ["good"]


def test_skips_sample_events():
    assert ids(parse_feed(feed(raw("fake", sample=True), raw("real")))) == ["real"]


@pytest.mark.parametrize("body", [b"<html>", b"[]", b"{}", b'{"events": 5}', b"\xff"])
def test_rejects_a_feed_in_the_wrong_shape(body):
    with pytest.raises(FeedError):
        parse_feed(body)


def test_search_filters():
    events = parse_feed(
        feed(
            raw("walk"),
            raw("salem", city="Salem"),
            raw("talk", title="Python talk", venue="Online", city=None),
            raw("over", start="2027-01-01T09:00:00-08:00", end="2027-01-01T10:00:00-08:00"),
        )
    )
    assert ids(search(events, now=NOW)) == ["walk", "salem", "talk"]
    assert ids(search(events, now=NOW, query="LOOP trail")) == ["walk", "salem"]
    assert ids(search(events, now=NOW, city=" portland ")) == ["walk"]
    assert ids(search(events, now=NOW, event_format="online")) == ["talk"]
    assert ids(search(events, now=NOW, limit=1)) == ["walk"]


def test_an_event_in_progress_still_shows():
    events = parse_feed(feed(raw("now")))
    during = datetime(2027, 1, 9, 18, 0, tzinfo=UTC)
    assert ids(search(events, now=during)) == ["now"]


class FakeFeed:
    def __init__(self):
        self.time, self.calls, self.down = 0.0, 0, False

    def fetch(self, url):
        self.calls += 1
        if self.down:
            raise FeedError("down")
        return feed(raw(f"v{self.calls}"))


def test_caches_then_refreshes():
    fake = FakeFeed()
    client = FeedClient(ttl_seconds=60, fetch=fake.fetch, clock=lambda: fake.time)
    assert ids(client.events()) == ids(client.events()) == ["v1"]
    fake.time = 61
    assert ids(client.events()) == ["v2"]


def test_serves_the_last_good_copy_when_a_refresh_fails():
    fake = FakeFeed()
    client = FeedClient(ttl_seconds=60, fetch=fake.fetch, clock=lambda: fake.time)
    client.events()
    fake.down, fake.time = True, 61
    assert ids(client.events()) == ["v1"]


def test_first_load_failure_is_reported():
    fake = FakeFeed()
    fake.down = True
    with pytest.raises(FeedError):
        FeedClient(fetch=fake.fetch).events()
