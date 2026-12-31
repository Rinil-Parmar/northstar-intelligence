"""OpenTelemetry tracing and structured JSON logging for this pillar.

One `trace_id` flows across the pillars through W3C trace context (the `traceparent`
header), injected on outbound calls and extracted on inbound ones by the httpx and
FastAPI instrumentations. Trace ids are always available; spans are only exported when
NORTHSTAR_TELEMETRY is set (to stdout) or OTEL_EXPORTER_OTLP_ENDPOINT points at a
collector, so the tests and a bare local run stay quiet.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import uuid
from datetime import UTC, datetime

from opentelemetry import trace
from opentelemetry.trace import format_trace_id

_PROVIDER_SET = False
_HTTPX_INSTRUMENTED = False


def _truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes", "on")


def export_enabled() -> bool:
    return _truthy(os.getenv("NORTHSTAR_TELEMETRY")) or bool(os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"))


def current_trace_id() -> str | None:
    """The active span's trace id as 32 hex chars, or None when no span is recording."""
    ctx = trace.get_current_span().get_span_context()
    if not ctx.is_valid:
        return None
    return format_trace_id(ctx.trace_id)


def trace_id() -> str:
    """The current trace id, or a new one when there is no span to take it from."""
    return current_trace_id() or str(uuid.uuid4())


class _JsonFormatter(logging.Formatter):
    def __init__(self, service_name: str) -> None:
        super().__init__()
        self._service = service_name

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "service": self._service,
            "logger": record.name,
            "message": record.getMessage(),
        }
        trace_id = current_trace_id()
        if trace_id:
            payload["trace_id"] = trace_id
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def configure_logging(service_name: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_JsonFormatter(service_name))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)


def setup_telemetry(app, service_name: str) -> None:
    """Instrument this FastAPI app and outbound httpx calls, and stamp every log with the trace id.

    Safe to call once per app. Trace ids and context propagation are always on; export is gated so
    nothing is shipped (or printed) unless NORTHSTAR_TELEMETRY or an OTLP endpoint is configured.
    """
    configure_logging(service_name)

    global _PROVIDER_SET, _HTTPX_INSTRUMENTED
    if not _PROVIDER_SET:
        _PROVIDER_SET = True
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider

        provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
        if export_enabled():
            from opentelemetry.sdk.trace.export import BatchSpanProcessor

            if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
                from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

                exporter = OTLPSpanExporter()
            else:
                from opentelemetry.sdk.trace.export import ConsoleSpanExporter

                exporter = ConsoleSpanExporter()
            provider.add_span_processor(BatchSpanProcessor(exporter))
        trace.set_tracer_provider(provider)

    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    try:
        FastAPIInstrumentor.instrument_app(app)
    except Exception:
        # Re-instrumenting the same app (for example across tests) must never crash the service.
        pass

    if not _HTTPX_INSTRUMENTED:
        _HTTPX_INSTRUMENTED = True
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

        HTTPXClientInstrumentor().instrument()
