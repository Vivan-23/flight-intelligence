"""Durable RabbitMQ publisher for V5/V6 flight-state observations."""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, Dict

import pika
from pika.exceptions import AMQPError, UnroutableError


EXCHANGE = "flight.events"
QUEUE = "flight.state.persist"
ROUTING_KEY = "flight.state.updated"
DEAD_LETTER_EXCHANGE = "flight.events.dlx"
DEAD_LETTER_QUEUE = "flight.state.dead"


class RabbitMQPublisher:
    """Publish persistent, confirmed flight-state events to RabbitMQ.

    The caller keeps ownership of flight/reference provisioning. This class only
    transports state observations, so the .NET worker remains the sole writer
    of queued states into PostgreSQL.
    """

    def __init__(self, url: str, *, retries: int = 5) -> None:
        self.url = url
        self.retries = retries
        self.connection: pika.BlockingConnection | None = None
        self.channel: pika.adapters.blocking_connection.BlockingChannel | None = None

    def publish_snapshot(self, snapshot: Dict[str, Any]) -> None:
        """Publish one tick's observations in a single AMQP transaction.

        One commit per tick replaces a broker confirmation per message. The
        commit returns only once the broker has accepted every message, and a
        failed tick is retried whole: event IDs are deterministic, so any
        message delivered twice is deduplicated by the consumer's inbox.
        """
        bodies = [
            (event_id, payload)
            for event_id, payload in (
                self._envelope(self._state_payload(o)) for o in snapshot["flights"]
            )
        ]
        if not bodies:
            return
        last_error: Exception | None = None
        for attempt in range(1, self.retries + 1):
            try:
                channel = self._tx_channel()
                for event_id, payload in bodies:
                    channel.basic_publish(
                        exchange=EXCHANGE,
                        routing_key=ROUTING_KEY,
                        body=payload,
                        properties=pika.BasicProperties(
                            content_type="application/json",
                            delivery_mode=2,
                            message_id=event_id,
                            type="flight.state.updated",
                        ),
                    )
                channel.tx_commit()
                return
            except (AMQPError, OSError) as exc:
                last_error = exc
                self.close()
                if attempt < self.retries:
                    time.sleep(attempt)
        raise RuntimeError("RabbitMQ did not commit the flight-state tick") from last_error

    @staticmethod
    def _state_payload(observation: Dict[str, Any]) -> Dict[str, Any]:
        state = observation["state"]
        return {
            "flightId": observation["flight_id"],
            "timestampUtc": state["timestamp"],
            "latitude": state["latitude"],
            "longitude": state["longitude"],
            "altitudeFt": state["altitude_ft"],
            "groundSpeedKt": state["ground_speed_kt"],
            "verticalRateFpm": state["vertical_rate_fpm"],
            "trackDeg": state["track_deg"],
            "accelerationKtPerSec": state["acceleration_kt_per_sec"],
            "turnRateDegPerSec": state["turn_rate_deg_per_sec"],
            "phase": state["phase"],
        }

    @staticmethod
    def _envelope(state: Dict[str, Any]):
        # A replay of the same flight/timestamp must not produce a second
        # database write or conflicting historical point.
        event_id = str(uuid.uuid5(uuid.NAMESPACE_URL,
            f"flight-state:{state['flightId']}:{state['timestampUtc']}"))
        payload = json.dumps({
            "eventId": event_id,
            "eventType": "flight.state.updated",
            "schemaVersion": 1,
            "publishedAtUtc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "data": state,
        }).encode("utf-8")
        return event_id, payload

    def _tx_channel(self):
        if getattr(self, "tx_channel", None) is not None and self.tx_channel.is_open:
            return self.tx_channel
        self._channel()  # declares topology and opens the connection
        channel = self.connection.channel()
        channel.tx_select()
        self.tx_channel = channel
        return channel

    def publish_state(self, state: Dict[str, Any]) -> None:
        # A replay of the same flight/timestamp must not produce a second
        # database write or conflicting historical point.
        event_id = str(uuid.uuid5(uuid.NAMESPACE_URL,
            f"flight-state:{state['flightId']}:{state['timestampUtc']}"))
        payload = json.dumps({
            "eventId": event_id,
            "eventType": "flight.state.updated",
            "schemaVersion": 1,
            "publishedAtUtc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "data": state,
        }).encode("utf-8")

        last_error: Exception | None = None
        for attempt in range(1, self.retries + 1):
            try:
                channel = self._channel()
                channel.basic_publish(
                    exchange=EXCHANGE,
                    routing_key=ROUTING_KEY,
                    body=payload,
                    properties=pika.BasicProperties(
                        content_type="application/json",
                        delivery_mode=2,
                        message_id=event_id,
                        type="flight.state.updated",
                    ),
                    mandatory=True,
                )
                return
            except (AMQPError, OSError, UnroutableError) as exc:
                last_error = exc
                self.close()
                if attempt < self.retries:
                    time.sleep(attempt)
        raise RuntimeError("RabbitMQ did not confirm flight-state publish") from last_error

    def wait_until_drained(self, *, timeout_seconds: float = 300.0, poll_seconds: float = 1.0) -> None:
        """Block until the persistence queue is empty.

        Recovery must not trim telemetry while pre-crash events are still
        queued: they would be persisted after the trim and mix the abandoned
        future with the replay. ``message_count`` excludes the (at most one,
        prefetch=1) unacknowledged delivery, so require two empty polls.
        """
        deadline = time.monotonic() + timeout_seconds
        empty_polls = 0
        while True:
            channel = self._channel()
            ok = channel.queue_declare(queue=QUEUE, passive=True)
            if ok.method.message_count == 0:
                empty_polls += 1
                if empty_polls >= 2:
                    return
            else:
                empty_polls = 0
            if time.monotonic() >= deadline:
                raise RuntimeError(
                    f"{QUEUE} still holds {ok.method.message_count} events after "
                    f"{timeout_seconds:.0f}s; refusing to trim recovery telemetry"
                )
            time.sleep(poll_seconds)

    def close(self) -> None:
        if self.connection is not None and self.connection.is_open:
            self.connection.close()
        self.connection = None
        self.channel = None
        self.tx_channel = None

    def _channel(self):
        if self.channel is not None and self.channel.is_open:
            return self.channel

        self.connection = pika.BlockingConnection(pika.URLParameters(self.url))
        channel = self.connection.channel()
        channel.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)
        channel.exchange_declare(exchange=DEAD_LETTER_EXCHANGE, exchange_type="topic", durable=True)
        channel.queue_declare(queue=DEAD_LETTER_QUEUE, durable=True)
        channel.queue_bind(DEAD_LETTER_QUEUE, DEAD_LETTER_EXCHANGE, ROUTING_KEY)
        channel.queue_declare(
            queue=QUEUE,
            durable=True,
            arguments={
                "x-dead-letter-exchange": DEAD_LETTER_EXCHANGE,
                "x-dead-letter-routing-key": ROUTING_KEY,
            },
        )
        channel.queue_bind(QUEUE, EXCHANGE, ROUTING_KEY)
        channel.confirm_delivery()
        self.channel = channel
        return channel
