"""Route generation pipeline: geocoding -> alternative routes -> checkpoints."""
from datetime import timedelta

from .geo import generate_checkpoints, iso_utc, parse_iso_datetime
from .ors_client import ORSClient

ROUTE_LABELS = ["Route 1", "Route 2", "Route 3"]


def generate_trip_routes(
    origin_text,
    destination_text,
    departure_datetime,
    checkpoint_interval_miles,
    client=None,
):
    """Resolve endpoints, fetch up to three routes and build distance-based checkpoints."""
    client = client or ORSClient()

    origin = client.geocode(origin_text)
    destination = client.geocode(destination_text)
    directions = client.get_routes(origin, destination)
    departure = parse_iso_datetime(departure_datetime)

    routes = []
    for idx, raw_route in enumerate(directions["routes"][:3]):
        duration_seconds = float(raw_route["duration_seconds"])
        arrival = departure + timedelta(seconds=duration_seconds)
        checkpoints = generate_checkpoints(
            raw_route["geometry"], checkpoint_interval_miles, departure, duration_seconds
        )
        routes.append({
            "id": f"route-{idx + 1}",
            "label": ROUTE_LABELS[idx],
            "geometry": raw_route["geometry"],
            "distance_miles": round(float(raw_route["distance_miles"]), 2),
            "duration_seconds": round(duration_seconds, 1),
            "duration_minutes": round(duration_seconds / 60.0, 1),
            "departure_time_iso": iso_utc(departure),
            "arrival_time_iso": iso_utc(arrival),
            "checkpoints": checkpoints,
        })

    return {
        "origin": origin,
        "destination": destination,
        "profile_used": directions["profile_used"],
        "checkpoint_interval_miles": checkpoint_interval_miles,
        "departure_time_iso": iso_utc(departure),
        "routes": routes,
    }
