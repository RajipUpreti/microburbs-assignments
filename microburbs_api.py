import json
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import requests


SANDBOX_BASE_URL = "https://www.microburbs.com.au/report_generator/api/sandbox"
DEFAULT_TIMEOUT_SECONDS = 20


@dataclass
class MicroburbsClient:
    """Simple client to call Microburbs Sandbox API.

    Attributes:
        token: Bearer token. For sandbox, typically "test".
        base_url: API base URL, defaults to sandbox host.
        timeout_seconds: Requests timeout.
    """

    token: str
    base_url: str = SANDBOX_BASE_URL
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }

    def get_properties(
        self,
        suburb: Optional[str] = None,
        state: Optional[str] = None,
        postcode: Optional[str] = None,
        page: Optional[int] = None,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch properties for sale.

        The sandbox documentation shows a GET to /suburb/properties with Bearer auth.
        Query parameters are not strictly specified, but common ones are passed through.
        Returns a list of property dicts on success.
        """

        url = f"{self.base_url}/suburb/properties"
        params: Dict[str, Any] = {}
        if suburb:
            params["suburb"] = suburb
        if state:
            params["state"] = state
        if postcode:
            params["postcode"] = postcode
        if page is not None:
            params["page"] = page
        if limit is not None:
            params["limit"] = limit

        response = requests.get(url, headers=self._headers(), params=params or None, timeout=self.timeout_seconds)
        response.raise_for_status()

        content_type = (response.headers.get("Content-Type") or "").lower()
        text_preview = (response.text or "").strip()[:200]

        try:
            if "json" in content_type or (text_preview.startswith("{") or text_preview.startswith("[")):
                payload = response.json()
            else:
                raise ValueError(
                    f"Expected JSON but got Content-Type '{content_type}'. Preview: '{text_preview}'"
                )
        except Exception as exc:  # noqa: BLE001
            raise ValueError(
                f"Failed to parse API response as JSON (status {response.status_code}). Preview: '{text_preview}'"
            ) from exc
        return normalize_properties_payload(payload)


def normalize_properties_payload(payload: Any) -> List[Dict[str, Any]]:
    """Attempt to normalize different plausible API response shapes into a list of dicts.

    Supports:
    - { "data": [...] }
    - { "results": [...] }
    - [ ... ] (already a list)
    """
    if isinstance(payload, list):
        raw_list = payload
    elif isinstance(payload, dict):
        if "data" in payload and isinstance(payload["data"], list):
            raw_list = payload["data"]
        elif "results" in payload and isinstance(payload["results"], list):
            raw_list = payload["results"]
        else:
            # Fallback: collect any list-like value
            list_like = next((v for v in payload.values() if isinstance(v, list)), [])
            raw_list = list_like
    else:
        raw_list = []

    return [unify_property_record(item) for item in raw_list if isinstance(item, dict)]


def unify_property_record(item: Dict[str, Any]) -> Dict[str, Any]:
    """Map varying keys to a consistent shape for the app UI.

    Fields produced:
    - id, address, suburb, state, postcode
    - price, bedrooms, bathrooms, car_spaces, property_type
    - latitude, longitude
    - listing_date, agency, url
    """
    # location handling
    lat, lon = extract_lat_lon(item)

    # generic helpers
    def first_not_none(keys: List[str], default=None):
        for k in keys:
            if k in item and item[k] is not None:
                return item[k]
        return default

    return {
        "id": first_not_none(["id", "property_id", "listingId", "listing_id", "_id", "uuid"]),
        "address": first_not_none(["address", "street_address", "streetAddress", "full_address"]) or "",
        "suburb": first_not_none(["suburb", "locality", "city"]),
        "state": first_not_none(["state", "region", "state_code"]),
        "postcode": first_not_none(["postcode", "postal_code", "post_code", "zip"]),
        "price": first_not_none(["price", "listPrice", "asking_price", "askingPrice", "display_price"]),
        "bedrooms": first_not_none(["bedrooms", "beds", "num_bedrooms"]),
        "bathrooms": first_not_none(["bathrooms", "baths", "num_bathrooms"]),
        "car_spaces": first_not_none(["car_spaces", "carSpaces", "parking", "carspots", "cars"]),
        "property_type": first_not_none(["property_type", "type", "dwelling_type"]),
        "latitude": lat,
        "longitude": lon,
        "listing_date": first_not_none(["listing_date", "listed_at", "dateListed", "created_at", "date_listed"]),
        "agency": first_not_none(["agency", "agent", "listing_agent", "agency_name"]),
        "url": first_not_none(["url", "listing_url", "permalink", "link"]),
        # Preserve original in case UI wants to show raw details
        "_raw": item,
    }


def extract_lat_lon(item: Dict[str, Any]) -> Tuple[Optional[float], Optional[float]]:
    # top-level common keys
    lat = item.get("lat") if isinstance(item.get("lat"), (int, float)) else item.get("latitude")
    lon = item.get("lng") if isinstance(item.get("lng"), (int, float)) else item.get("longitude")
    if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
        return float(lat), float(lon)

    # nested location
    for key in ["location", "coords", "coordinate", "geometry"]:
        loc = item.get(key)
        if isinstance(loc, dict):
            lat2 = loc.get("lat") or loc.get("latitude")
            lon2 = loc.get("lng") or loc.get("longitude") or loc.get("lon")
            if isinstance(lat2, (int, float)) and isinstance(lon2, (int, float)):
                return float(lat2), float(lon2)
        # geojson-like
        if isinstance(loc, dict) and "coordinates" in loc and isinstance(loc["coordinates"], (list, tuple)) and len(loc["coordinates"]) >= 2:
            lon2, lat2 = loc["coordinates"][0], loc["coordinates"][1]
            if isinstance(lat2, (int, float)) and isinstance(lon2, (int, float)):
                return float(lat2), float(lon2)

    return None, None


def load_sample_data(path: Optional[str] = None) -> List[Dict[str, Any]]:
    if path is None:
        base = os.path.dirname(os.path.abspath(__file__))
        path = os.path.join(base, "sample_data", "properties_sample.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [unify_property_record(item) for item in data]
    except Exception:
        return []


def get_token_from_env(default: str = "test") -> str:
    return os.getenv("MB_API_TOKEN", default)


