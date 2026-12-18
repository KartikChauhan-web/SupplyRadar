"""Estimate transport cost and delivery days between two cities. Pure Python, no web code."""
from functools import lru_cache
from math import asin, ceil, cos, radians, sin, sqrt

# Assumptions. Replace them with your own transport rates.
ROAD_FACTOR = 1.3  # road distance compared with a straight line
MODES = {
    "Standard": {"base_cost": 4, "cost_per_km": 0.015, "km_per_day": 450},
    "Express": {"base_cost": 7, "cost_per_km": 0.024, "km_per_day": 900},
}  # costs are rupees per unit

# Latitude and longitude. Add a city here to use it anywhere in the app.
CITIES = {
    "Ahmedabad": (23.02, 72.57), "Aurangabad": (19.88, 75.34), "Bengaluru": (12.97, 77.59),
    "Chennai": (13.08, 80.27), "Coimbatore": (11.02, 76.96), "Delhi": (28.61, 77.21),
    "Faridabad": (28.41, 77.32), "Gurugram": (28.46, 77.03), "Halol": (22.50, 73.47),
    "Hosur": (12.74, 77.83), "Hyderabad": (17.39, 78.49), "Indore": (22.72, 75.86),
    "Jaipur": (26.91, 75.79), "Jamshedpur": (22.80, 86.20), "Kanpur": (26.45, 80.33),
    "Kolkata": (22.57, 88.36), "Lucknow": (26.85, 80.95), "Ludhiana": (30.90, 75.86),
    "Manesar": (28.35, 76.94), "Mumbai": (19.08, 72.88), "Nagpur": (21.15, 79.09),
    "Nashik": (19.99, 73.79), "Pantnagar": (29.03, 79.48), "Pithampur": (22.61, 75.68),
    "Pune": (18.52, 73.86), "Rajkot": (22.30, 70.80), "Sanand": (22.99, 72.38),
    "Surat": (21.17, 72.83), "Vadodara": (22.31, 73.18),
}
_POSITIONS = {name.lower(): position for name, position in CITIES.items()}


def position(city):
    """(latitude, longitude), or None if the city is not listed."""
    return _POSITIONS.get(city.strip().lower())


def distance_km(a, b):
    """Estimated road distance between two (latitude, longitude) positions."""
    lat1, lon1, lat2, lon2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return ROAD_FACTOR * 2 * 6371 * asin(sqrt(h))


@lru_cache(maxsize=10_000)
def options(from_city, to_city):
    """One option per transport mode. Empty if either city is not listed."""
    a, b = position(from_city), position(to_city)
    if not a or not b:
        return ()
    km = distance_km(a, b)
    return tuple({"mode": mode, "distance_km": round(km),
                  "cost_per_unit": round(m["base_cost"] + m["cost_per_km"] * km, 2),
                  "delivery_days": max(1, ceil(km / m["km_per_day"]))}
                 for mode, m in MODES.items())
