"""Real POIs for the active Wuhan visit demo. Never reassign community reviews."""

import logging
import os
from itertools import batched

from fastapi import HTTPException

from app.modules import maps

# Same slots as visits.samples.SAMPLES. Replacement orders keep their demo requester.
POIS = {
    0: "B0K3YS81U8",
    1: "B0K0CSBLIO",
    2: "B0LK17D2MO",
    7: "B001B16Y56",
    8: "B0FFL4XTW3",
    9: "B001B1C9CL",
    10: "B001B1ASJQ",
    11: "B0GRO75N1B",
    12: "B0FFFFP4TK",
    13: "B0FFH0J8MZ",
    14: "B0H6LSD92D",
    15: "B0KDGULANL",
    16: "B001B1FOKC",
    17: "B0FFGCIG85",
    18: "B001B1C5IB",
    19: "B0FFH7KJNE",
    20: "B001B09HT3",
    21: "B0M297UUGB",
    22: "B001B1CASS",
    23: "B0HK9ZXESG",
    24: "B0HDOD5PPC",
    25: "B0LR1XULU2",
    26: "B0G1FXU9VO",
}
locations = {}


def load():
    locations.clear()
    if os.getenv("TRACE_SAMPLE") != "1" or not maps.online():
        return
    slots = {poi: f"observer-visit-preview-{i}" for i, poi in POIS.items()}
    for ids in batched(slots, 10):
        try:
            result = maps.request_amap("v5/place/detail", id="|".join(ids))
        except HTTPException:
            break
        for item in maps.parse_pois(result):
            if item["id"] in ids and item["city"] == "武汉市":
                locations[slots[item["id"]]] = item
    if len(locations) < len(slots):
        logging.getLogger("uvicorn.error").warning(
            "AMap resolved %d/%d preview locations. Unavailable POIs stay labelled as samples.",
            len(locations),
            len(slots),
        )


def example():
    start = locations.get("observer-visit-preview-15")
    end = locations.get("observer-visit-preview-17")
    return [start, end] if start and end else None


def location(task):
    return locations.get(task.requester_id)
