import json
import pytest

from app.services import queue


class FakeRedis:
    def __init__(self, delivery_count=1, claimed=None):
        self.xadd_calls = []
        self.xack_calls = []
        self.xautoclaim_calls = []
        self.delivery_count = delivery_count
        self.claimed = claimed or []

    async def xadd(self, name, fields, maxlen=None, approximate=True):
        self.xadd_calls.append(
            {
                "name": name,
                "fields": fields,
                "maxlen": maxlen,
                "approximate": approximate,
            }
        )
        return "1-0"

    async def xack(self, name, groupname, message_id):
        self.xack_calls.append((name, groupname, message_id))
        return 1

    async def xpending_range(self, name, groupname, min, max, count):
        return [{"message_id": min, "times_delivered": self.delivery_count}]

    async def xautoclaim(self, name, groupname, consumername, min_idle_time, start_id, count):
        self.xautoclaim_calls.append(
            {
                "name": name,
                "groupname": groupname,
                "consumername": consumername,
                "min_idle_time": min_idle_time,
                "start_id": start_id,
                "count": count,
            }
        )
        return ("0-0", self.claimed, [])


@pytest.mark.asyncio
async def test_enqueue_events_uses_maxlen(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(queue, "redis_client", fake)

    count = await queue.enqueue_events([{"type": "page_view"}])

    assert count == 1
    assert len(fake.xadd_calls) == 1
    call = fake.xadd_calls[0]
    assert call["name"] == queue.STREAM_NAME
    assert call["maxlen"] == queue.STREAM_MAXLEN
    assert call["approximate"] is True


@pytest.mark.asyncio
async def test_process_message_acks_on_success(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(queue, "redis_client", fake)
    received = []

    async def processor(event):
        received.append(event)

    ok = await queue.process_message(
        "1-0",
        {"data": json.dumps({"type": "page_view"})},
        processor,
    )

    assert ok is True
    assert received == [{"type": "page_view"}]
    assert fake.xack_calls == [
        (queue.STREAM_NAME, queue.CONSUMER_GROUP, "1-0")
    ]


@pytest.mark.asyncio
async def test_process_message_leaves_pending_before_max_attempts(monkeypatch):
    fake = FakeRedis(delivery_count=1)
    monkeypatch.setattr(queue, "redis_client", fake)

    async def failing_processor(event):
        raise RuntimeError("boom")

    ok = await queue.process_message(
        "2-0",
        {"data": json.dumps({"type": "page_view"})},
        failing_processor,
    )

    assert ok is False
    assert fake.xack_calls == []
    assert fake.xadd_calls == []


@pytest.mark.asyncio
async def test_process_message_moves_to_dlq_after_max_attempts(monkeypatch):
    fake = FakeRedis(delivery_count=queue.MAX_DELIVERY_ATTEMPTS)
    monkeypatch.setattr(queue, "redis_client", fake)

    async def failing_processor(event):
        raise RuntimeError("poison event")

    ok = await queue.process_message(
        "3-0",
        {"data": json.dumps({"type": "page_view"})},
        failing_processor,
    )

    assert ok is False
    assert len(fake.xadd_calls) == 1
    dlq_call = fake.xadd_calls[0]
    assert dlq_call["name"] == queue.DLQ_STREAM_NAME
    assert dlq_call["maxlen"] == queue.DLQ_MAXLEN
    assert dlq_call["approximate"] is True
    assert dlq_call["fields"]["original_id"] == "3-0"
    assert dlq_call["fields"]["attempts"] == str(queue.MAX_DELIVERY_ATTEMPTS)
    assert "poison event" in dlq_call["fields"]["error"]
    assert fake.xack_calls == [
        (queue.STREAM_NAME, queue.CONSUMER_GROUP, "3-0")
    ]


@pytest.mark.asyncio
async def test_reclaim_pending_messages_uses_xautoclaim(monkeypatch):
    fake = FakeRedis(
        claimed=[("4-0", {"data": json.dumps({"type": "button_click"})})]
    )
    monkeypatch.setattr(queue, "redis_client", fake)
    received = []

    async def processor(event):
        received.append(event)

    reclaimed = await queue.reclaim_pending_messages(processor)

    assert reclaimed == 1
    assert len(fake.xautoclaim_calls) == 1
    assert received == [{"type": "button_click"}]
    assert fake.xack_calls == [
        (queue.STREAM_NAME, queue.CONSUMER_GROUP, "4-0")
    ]
