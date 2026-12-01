"""Keep geographic search centers out of Uvicorn's access log."""
import logging
from urllib.parse import parse_qsl


class GeographicQueryFilter(logging.Filter):
    def filter(self, record):
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and isinstance(args[2], str):
            path, _, query = args[2].partition("?")
            if path.rstrip("/") == "/api/activities" and any(
                name in {"lat", "lon", "radius_km"} for name, _ in parse_qsl(query, keep_blank_values=True)
            ):
                record.args = (*args[:2], path, *args[3:])
        return True


def install_geographic_log_filter():
    logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(item, GeographicQueryFilter) for item in logger.filters):
        logger.addFilter(GeographicQueryFilter())
