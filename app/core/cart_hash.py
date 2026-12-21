import hashlib
import json


def cart_hash(restaurant_id: str, lines: dict[str, int], address: tuple[float, float]) -> str:
    canonical = {
        "restaurant_id": restaurant_id,
        "lines": sorted([dish_id, qty] for dish_id, qty in lines.items()),
        "address": list(address),
    }
    blob = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()
