import logging
import os

from fastapi import FastAPI

from app.core.config import settings

logger = logging.getLogger(__name__)


def setup_sentry() -> None:
    if not settings.SENTRY_DSN:
        return

    try:
        import sentry_sdk
    except ImportError:
        logger.warning("sentry_sdk nao instalado, ignorando setup do Sentry")
        return

    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        environment=settings.ENVIRONMENT,
        traces_sample_rate=0.1,
        # O SDK 3 coleta mais dados por padrao. Restringe ao que o 2.x enviava:
        # sem cookies (sessao do Supabase), sem corpo de request (pode ter dados
        # pessoais), sem dados do usuario e sem parametros das queries SQL.
        data_collection={
            "user_info": False,
            "cookies": {"mode": "off"},
            "http_bodies": [],
            "database_query_data": False,
        },
    )


def setup_telemetry(app: FastAPI) -> None:
    if not settings.OTEL_EXPORTER_OTLP_ENDPOINT:
        return

    os.environ["OTEL_EXPORTER_OTLP_ENDPOINT"] = settings.OTEL_EXPORTER_OTLP_ENDPOINT
    os.environ["OTEL_EXPORTER_OTLP_HEADERS"] = settings.OTEL_EXPORTER_OTLP_HEADERS

    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import SERVICE_NAME, Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    resource = Resource.create({SERVICE_NAME: settings.SERVICE_NAME})
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
