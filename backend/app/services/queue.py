# app/services/queue.py

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any
import redis.asyncio as redis
from redis.exceptions import ConnectionError, TimeoutError

from app.config import settings

logger = logging.getLogger(__name__)

STREAM_NAME = "signalsnap:events"
DLQ_STREAM_NAME = "signalsnap:events:dlq"
CONSUMER_GROUP = "signalsnap-workers"
CONSUMER_NAME = "worker-1"

STREAM_MAXLEN = 10_000
DLQ_MAXLEN = 10_000
MAX_DELIVERY_ATTEMPTS = 3
CLAIM_MIN_IDLE_MS = 60_000
CLAIM_BATCH_SIZE = 10
RECLAIM_INTERVAL_SECONDS = 15


redis_client = redis.from_url(
    settings.REDIS_URL,
    decode_responses=True,
    socket_connect_timeout=5,
    socket_timeout=10,
)

async def ensure_consumer_group() -> None:
    """
    Create the Redis Stream consumer group if it doesn't exist.
    """

    try:
        await redis_client.xgroup_create(
            name=STREAM_NAME,
            groupname=CONSUMER_GROUP,
            id="0",
            mkstream=True,
        )

        logger.info(
            "[queue] created consumer group %s",
            CONSUMER_GROUP,
        )

    except redis.ResponseError as exc:
        # BUSYGROUP means the group already exists.
        if "BUSYGROUP" not in str(exc):
            raise


async def enqueue_events(events: list[dict[str, Any]]) -> int:
    """
    Add tracking events to the Redis Stream with approximate MAXLEN trimming.
    """

    if not events:
        return 0

    for event in events:
        await redis_client.xadd(
            STREAM_NAME,
            {
                "data": json.dumps(event),
            },
            maxlen=STREAM_MAXLEN,
            approximate=True,
        )

    return len(events)


async def _get_delivery_count(message_id: str) -> int:
    """
    Return how many times a pending message has been delivered to this group.
    """

    try:
        entries = await redis_client.xpending_range(
            STREAM_NAME,
            CONSUMER_GROUP,
            min=message_id,
            max=message_id,
            count=1,
        )
        if entries:
            return int(entries[0].get("times_delivered", 1))
    except Exception:
        logger.exception(
            "[queue] failed checking delivery count for %s",
            message_id,
        )

    return 1


async def _move_to_dlq(
    message_id: str,
    fields: dict[str, Any],
    error: str,
    attempts: int,
) -> None:
    """
    Push a poison message to the dead-letter stream and ACK the original.
    """

    await redis_client.xadd(
        DLQ_STREAM_NAME,
        {
            "original_id": message_id,
            "data": fields.get("data", ""),
            "error": error[:1000],
            "attempts": str(attempts),
        },
        maxlen=DLQ_MAXLEN,
        approximate=True,
    )
    await redis_client.xack(
        STREAM_NAME,
        CONSUMER_GROUP,
        message_id,
    )
    logger.warning(
        "[queue] moved message %s to DLQ %s after %d attempt(s): %s",
        message_id,
        DLQ_STREAM_NAME,
        attempts,
        error,
    )


async def process_message(
    message_id: str,
    fields: dict[str, Any],
    processor: Callable[[dict[str, Any]], Awaitable[None]],
) -> bool:
    """
    Process a single stream message.

    - Acknowledges on success.
    - Leaves failed messages pending until MAX_DELIVERY_ATTEMPTS is reached.
    - Moves poison/exhausted messages to DLQ_STREAM_NAME and ACKs them.
    """

    raw_data = fields.get("data")

    if not raw_data:
        logger.error(
            "[queue] message %s has no data; moving to DLQ",
            message_id,
        )
        await _move_to_dlq(
            message_id=message_id,
            fields=fields,
            error="missing data field",
            attempts=1,
        )
        return False

    try:
        event = json.loads(raw_data)
        await processor(event)
        await redis_client.xack(
            STREAM_NAME,
            CONSUMER_GROUP,
            message_id,
        )
        logger.debug("[queue] processed %s", message_id)
        return True

    except Exception as exc:
        attempts = await _get_delivery_count(message_id)

        if attempts >= MAX_DELIVERY_ATTEMPTS:
            await _move_to_dlq(
                message_id=message_id,
                fields=fields,
                error=str(exc),
                attempts=attempts,
            )
        else:
            logger.exception(
                "[queue] failed processing message %s (attempt %d/%d); will retry",
                message_id,
                attempts,
                MAX_DELIVERY_ATTEMPTS,
            )

        return False


async def reclaim_pending_messages(
    processor: Callable[[dict[str, Any]], Awaitable[None]],
    min_idle_ms: int = CLAIM_MIN_IDLE_MS,
    count: int = CLAIM_BATCH_SIZE,
) -> int:
    """
    Claim and retry stale pending messages using XAUTOCLAIM.
    """

    result = await redis_client.xautoclaim(
        name=STREAM_NAME,
        groupname=CONSUMER_GROUP,
        consumername=CONSUMER_NAME,
        min_idle_time=min_idle_ms,
        start_id="0-0",
        count=count,
    )

    # redis-py returns (next_start_id, messages, deleted_ids)
    claimed_messages = result[1] if len(result) > 1 else []

    if not claimed_messages:
        return 0

    for message_id, fields in claimed_messages:
        await process_message(message_id, fields, processor)

    return len(claimed_messages)


async def consume_events(
    processor: Callable[[dict[str, Any]], Awaitable[None]],
) -> None:
    """
    Continuously consume events from the Redis Stream.

    Pending failed messages are retried via XAUTOCLAIM and moved to the
    dead-letter stream after MAX_DELIVERY_ATTEMPTS failures.
    """

    await ensure_consumer_group()

    logger.info(
        "[queue] listening on %s as %s (dlq=%s, max_attempts=%d)",
        STREAM_NAME,
        CONSUMER_NAME,
        DLQ_STREAM_NAME,
        MAX_DELIVERY_ATTEMPTS,
    )

    last_reclaim = 0.0

    while True:
        try:
            now = time.monotonic()
            if now - last_reclaim >= RECLAIM_INTERVAL_SECONDS:
                await reclaim_pending_messages(processor)
                last_reclaim = now

            messages = await redis_client.xreadgroup(
                groupname=CONSUMER_GROUP,
                consumername=CONSUMER_NAME,
                streams={
                    STREAM_NAME: ">",
                },
                count=10,
                block=5000,
            )

            if not messages:
                continue

            for _, entries in messages:
                for message_id, fields in entries:
                    await process_message(message_id, fields, processor)

        except TimeoutError:
            # The blocking read timed out.
            # This is not a fatal worker error.
            continue

        except ConnectionError:
            logger.exception(
                "[queue] Redis connection lost; retrying in 2 seconds"
            )

            await asyncio.sleep(2)

        except Exception:
            logger.exception(
                "[queue] unexpected consumer error; retrying in 2 seconds"
            )

            await asyncio.sleep(2)


async def close_queue() -> None:
    await redis_client.aclose()