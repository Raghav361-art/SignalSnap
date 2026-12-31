import pytest
from datetime import datetime, timedelta, timezone

from app.models.session import Session
from app.services.session import find_or_create_session


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalars(self):
        return self

    def first(self):
        if isinstance(self.value, list):
            return self.value[0] if self.value else None
        return self.value

    def scalar_one_or_none(self):
        if isinstance(self.value, list):
            return self.value[0] if self.value else None
        return self.value


class FakeDB:
    def __init__(self, existing=None):
        self.sessions = [existing] if existing is not None else []
        self.added = []
        self.flushed = False
        self._next_id = len(self.sessions) + 1

    async def execute(self, statement):
        if not self.sessions:
            return FakeResult(None)

        # Mirror the real query: most recent session for the visitor by
        # coalesce(end_time, start_time) DESC, id DESC.
        ordered = sorted(
            self.sessions,
            key=lambda s: (s.end_time or s.start_time, s.id or 0),
            reverse=True,
        )
        return FakeResult(ordered[0])

    def add(self, obj):
        if obj.id is None:
            obj.id = self._next_id
            self._next_id += 1
        self.sessions.append(obj)
        self.added.append(obj)

    async def flush(self):
        self.flushed = True


@pytest.mark.asyncio
async def test_creates_session_when_missing():
    now = datetime.now(timezone.utc)

    db = FakeDB()

    session, created = await find_or_create_session(
        db=db,
        visitor_id="v_test",
        client_session_id="s_test",
        timestamp=now,
    )

    assert created is True
    assert session.session_id == "s_test"
    assert session.visitor_id == "v_test"
    assert db.flushed is True


@pytest.mark.asyncio
async def test_reuses_active_session():
    now = datetime.now(timezone.utc)

    existing = Session(
        id=1,
        session_id="s_test",
        visitor_id="v_test",
        start_time=now - timedelta(minutes=5),
        end_time=now - timedelta(minutes=1),
        duration=60,
        page_count=1,
    )

    db = FakeDB(existing)

    session, created = await find_or_create_session(
        db=db,
        visitor_id="v_test",
        client_session_id="s_test",
        timestamp=now,
    )

    assert created is False
    assert session is existing
    assert session.end_time == now


@pytest.mark.asyncio
async def test_creates_new_server_session_after_timeout():
    now = datetime.now(timezone.utc)

    existing = Session(
        id=1,
        session_id="s_test",
        visitor_id="v_test",
        start_time=now - timedelta(hours=1),
        end_time=now - timedelta(minutes=31),
        duration=60,
        page_count=1,
    )

    db = FakeDB(existing)

    session, created = await find_or_create_session(
        db=db,
        visitor_id="v_test",
        client_session_id="s_test",
        timestamp=now,
    )

    assert created is True
    assert session.session_id != "s_test"
    assert session.session_id.startswith("s_")


@pytest.mark.asyncio
async def test_multiple_events_after_timeout_reuse_new_session():
    base = datetime.now(timezone.utc)
    db = FakeDB()

    # Event 1 at T=0 creates the initial session using the browser ID.
    s1, created1 = await find_or_create_session(
        db=db,
        visitor_id="v_test",
        client_session_id="s_browser",
        timestamp=base,
    )
    assert created1 is True
    assert s1.session_id == "s_browser"

    # Event 2 at T=31m (browser still sends s_browser) expires s1 and creates s2.
    s2, created2 = await find_or_create_session(
        db=db,
        visitor_id="v_test",
        client_session_id="s_browser",
        timestamp=base + timedelta(minutes=31),
    )
    assert created2 is True
    assert s2.session_id != "s_browser"
    assert s1.end_time == base

    # Events 3 and 4 at T=32m and T=35m (browser STILL sends s_browser)
    # must reuse s2 instead of creating new sessions every time.
    s3, created3 = await find_or_create_session(
        db=db,
        visitor_id="v_test",
        client_session_id="s_browser",
        timestamp=base + timedelta(minutes=32),
    )
    assert created3 is False
    assert s3.session_id == s2.session_id

    s4, created4 = await find_or_create_session(
        db=db,
        visitor_id="v_test",
        client_session_id="s_browser",
        timestamp=base + timedelta(minutes=35),
    )
    assert created4 is False
    assert s4.session_id == s2.session_id
    assert s2.end_time == base + timedelta(minutes=35)

    # Event 5 at T=66m (31m after s2's last activity) creates s3.
    s5, created5 = await find_or_create_session(
        db=db,
        visitor_id="v_test",
        client_session_id="s_browser",
        timestamp=base + timedelta(minutes=66),
    )
    assert created5 is True
    assert s5.session_id not in {"s_browser", s2.session_id}
    assert s2.end_time == base + timedelta(minutes=35)

    # Event 6 at T=67m reuses s5.
    s6, created6 = await find_or_create_session(
        db=db,
        visitor_id="v_test",
        client_session_id="s_browser",
        timestamp=base + timedelta(minutes=67),
    )
    assert created6 is False
    assert s6.session_id == s5.session_id
    assert len(db.sessions) == 3


@pytest.mark.asyncio
async def test_out_of_order_event_does_not_rewind_end_time():
    now = datetime.now(timezone.utc)
    existing = Session(
        id=1,
        session_id="s_test",
        visitor_id="v_test",
        start_time=now - timedelta(minutes=10),
        end_time=now - timedelta(minutes=1),
        duration=540,
        page_count=2,
    )
    db = FakeDB(existing)

    session, created = await find_or_create_session(
        db=db,
        visitor_id="v_test",
        client_session_id="s_test",
        timestamp=now - timedelta(minutes=5),
    )
    assert created is False
    assert session is existing
    assert session.end_time == now - timedelta(minutes=1)