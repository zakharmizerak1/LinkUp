"""SQLite equivalents of the PostgreSQL functions from migration 0003."""
from math import asin, cos, radians, sin, sqrt


def jaccard_percent(common_count, union_count):
    if common_count is None or union_count is None or not 0 <= common_count <= union_count:
        return None
    return 100 * common_count / union_count if union_count else 0


def distance_km(lat1, lon1, lat2, lon2):
    if any(value is None for value in (lat1, lon1, lat2, lon2)):
        return None
    if not (-90 <= lat1 <= 90 and -90 <= lat2 <= 90 and
            -180 <= lon1 <= 180 and -180 <= lon2 <= 180):
        return None
    a = sin(radians(lat2 - lat1) / 2) ** 2
    a += cos(radians(lat1)) * cos(radians(lat2)) * sin(radians(lon2 - lon1) / 2) ** 2
    return 12742 * asin(sqrt(min(1, max(0, a))))
