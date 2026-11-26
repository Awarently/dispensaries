"""ZIP-centroid distance helpers (offline, via the `zipcodes` package)."""
from functools import lru_cache
from math import asin, cos, radians, sin, sqrt

import zipcodes


@lru_cache(maxsize=4096)
def zip_latlon(zip_code):
    """Return (lat, lon) for a 5-digit US ZIP, or None if unknown."""
    try:
        m = zipcodes.matching(str(zip_code)[:5])
    except (TypeError, ValueError):
        return None
    if not m:
        return None
    return float(m[0]["lat"]), float(m[0]["long"])


def miles(a, b):
    lat1, lon1, lat2, lon2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 3958.8 * 2 * asin(sqrt(h))
