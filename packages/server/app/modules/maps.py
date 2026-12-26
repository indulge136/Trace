"""AMap adapter. Internal points always use WGS84 latitude, longitude."""

import json
import logging
import os
import re
from collections import deque
from datetime import datetime
from http.client import HTTPException
from threading import Lock
from time import monotonic
from typing import Literal
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen
from zoneinfo import ZoneInfo

from eviltransform import gcj2wgs_exact, wgs2gcj
from fastapi import APIRouter, Request, Response
from pydantic import Field

from app.core import DATA_DIR, DB, fail, get_place
from app.modules.places.schemas import Input, Point

router = APIRouter(tags=["地图"])
log = logging.getLogger("uvicorn.error")
Mode = Literal["walking", "bicycling", "driving"]
_lock = Lock()
_windows = {}
LIMITS = {"search": 5000, "lbs": 150000, "map": 1500000}


def js_key():
    if os.getenv("TRACE_MAP_PROVIDER") == "amap" and os.getenv("AMAP_SECURITY_CODE"):
        return os.getenv("AMAP_JS_KEY", "")
    return ""


def online():
    return bool(js_key() and os.getenv("AMAP_WEB_SERVICE_KEY"))


def consume(group):
    # Per-process protection for the single-worker Compose deployment.
    with _lock:
        window = _windows.setdefault(group, deque())
        t = monotonic()
        while window and t - window[0] >= 1:
            window.popleft()
        if len(window) >= (10 if group == "map" else 3):
            fail(429, "地图请求频繁，请稍后再试")
        window.append(t)
        month = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m")
        usage = DATA_DIR / f"amap-{month}.json"
        try:
            counts = json.loads(usage.read_text()) if usage.exists() else {}
            count = counts.get(group, 0) + 1
            limit = int(os.getenv("AMAP_" + group.upper() + "_BUDGET") or LIMITS[group])
            if count > limit:
                fail(429, "本服务的地图调用预算已用完，请联系管理员")
            counts[group] = count
            temp = usage.with_suffix(".tmp")
            temp.write_text(json.dumps(counts))
            temp.replace(usage)
        except (OSError, ValueError, TypeError, AttributeError):
            fail(503, "地图服务计数不可用，请检查预算配置和数据卷")
        if count in {1, int(limit * 0.8), limit} or count % 100 == 0:
            log.log(
                logging.WARNING if count >= limit * 0.8 else logging.INFO,
                "AMap %s %s requests %d/%d",
                month,
                group,
                count,
                limit,
            )


def fetch(path, params):
    url = "https://restapi.amap.com/" + path + "?" + urlencode(params)
    for attempt in range(2):
        try:
            with urlopen(url, timeout=5) as r:
                return r.read(4_000_000)
        except URLError as exc:
            # Only retry connection failures before receiving an HTTP response.
            if attempt or not isinstance(exc.reason, OSError):
                break
            consume(
                "map"
                if path == "v3/log/init"
                else "search"
                if path.startswith("v5/place/")
                else "lbs"
            )
        except (OSError, ValueError, HTTPException):
            break
    fail(503, "暂时无法连接高德，请稍后重试")


@router.get("/_AMapService/v3/log/init", include_in_schema=False)
def init_map(request: Request):
    # Only the SDK bootstrap endpoint needs the JS security code. No general proxy.
    args = dict(request.query_params)
    if (
        not js_key()
        or args.get("key") != js_key()
        or request.headers.get("sec-fetch-site") == "cross-site"
    ):
        fail(403, "地图初始化不可用")
    if not re.fullmatch(r"[\w.$]+", args.get("callback", "")):
        fail(422, "无效地图回调")
    consume("map")
    args["jscode"] = os.environ["AMAP_SECURITY_CODE"]
    raw = fetch("v3/log/init", args)
    if os.environ["AMAP_SECURITY_CODE"].encode() in raw:
        fail(503, "地图初始化失败")
    return Response(raw, media_type="application/javascript")


def request_amap(path, **args):
    if not online():
        fail(503, "尚未启用高德地图服务")
    consume("search" if path.startswith("v5/place/") else "lbs")
    raw = fetch(path, {**args, "key": os.environ["AMAP_WEB_SERVICE_KEY"]})
    try:
        data = json.loads(raw)
    except ValueError:
        fail(503, "地图服务响应异常")
    if not isinstance(data, dict) or str(data.get("status")) != "1":
        code = str(data.get("infocode", "")) if isinstance(data, dict) else ""
        if code in ("10003", "10004", "10020", "10021", "10044"):
            fail(429, "高德服务配额受限，请稍后再试")
        fail(503, "高德服务暂不可用，请检查配置或稍后再试")
    return data


def location(point):
    lat, lon = wgs2gcj(*point)
    return f"{lon:.6f},{lat:.6f}"


def from_amap(value):
    lon, lat = map(float, value.split(","))
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError("invalid coordinates")
    return gcj2wgs_exact(lat, lon)


class Search(Input):
    q: str = Field("", max_length=100)
    center: Point | None = None


@router.post("/maps/search")
def search(data: Search):
    if not data.center and not data.q:
        fail(422, "请输入地点名称")
    params = {"page_size": 8, "keywords": data.q}
    if data.center:
        params.update(
            location=location((data.center.lat, data.center.lon)),
            radius=3000,
            sortrule="distance",
        )
    result = request_amap("v5/place/" + ("around" if data.center else "text"), **params)
    return {"items": parse_pois(result)}


def parse_pois(result):
    items = []
    for p in result.get("pois") or []:
        try:
            lat, lon = from_amap(p["location"])
            if not all(isinstance(p.get(k), str) and p[k] for k in ("name", "id")):
                continue
            items.append(
                {
                    "id": p["id"],
                    "name": p["name"],
                    "city": p.get("cityname") or p.get("pname") or "",
                    "address": "".join(
                        p.get(k) or "" for k in ("cityname", "adname", "address")
                    ),
                    "lat": lat,
                    "lon": lon,
                }
            )
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
    return items


def verified_place(poi_id, name):
    if not re.fullmatch(r"[A-Za-z0-9]{1,40}", poi_id):
        fail(422, "高德地点编号无效")
    for item in parse_pois(request_amap("v5/place/detail", id=poi_id)):
        if item["id"] == poi_id and item["name"] == name:
            return item
    fail(422, "高德地点已变更或不存在，请重新搜索并选择")


class Address(Input):
    address: str = Field(min_length=2, max_length=200)


@router.post("/maps/geocode", response_model=Point)
def geocode(data: Address):
    result = request_amap("v3/geocode/geo", address=data.address)
    try:
        lat, lon = from_amap(result["geocodes"][0]["location"])
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        fail(422, "未能识别此地址，请补充城市和街道或手动标点")
    return Point(lat=lat, lon=lon)


@router.post("/maps/places/{place_id}")
def business(place_id: str, db: DB):
    place = get_place(db, place_id)
    if place.provider != "amap" or not re.fullmatch(
        r"[A-Za-z0-9]+", place.external_id or ""
    ):
        fail(404, "该地点没有关联高德")
    result = request_amap(
        "v5/place/detail", id=place.external_id, show_fields="business"
    )
    for poi in result.get("pois") or []:
        if poi.get("id") == place.external_id:
            details = poi.get("business") or {}
            return {
                "address": poi.get("address") or "",
                "hours": details.get("opentime_today")
                or details.get("opentime_week")
                or "",
            }
    fail(404, "暂无高德地点信息")


@router.post("/maps/address")
def address(point: Point):
    data = request_amap(
        "v3/geocode/regeo", location=location((point.lat, point.lon)), extensions="base"
    )
    return {"address": (data.get("regeocode") or {}).get("formatted_address") or ""}


def directions(start, end, mode: Mode):
    result = request_amap(
        "v5/direction/" + mode,
        origin=location(start),
        destination=location(end),
        show_fields="cost,polyline",
    )
    try:
        route = result["route"]["paths"][0]
        points = []
        for step in route["steps"]:
            for raw in step["polyline"].split(";"):
                if raw and (not points or raw != points[-1]):
                    points.append(raw)
        if len(points) < 2:
            raise ValueError
        duration = (route.get("cost") or {}).get("duration") or route.get("duration")
        return {
            "source": "amap",
            "path": [from_amap(p) for p in points],
            "length_m": int(route["distance"]),
            "duration_s": int(duration) if duration else None,
        }
    except (AttributeError, ValueError, TypeError, KeyError, IndexError):
        fail(503, "未能取得高德路线，请更换出行方式或起终点")


class Leg(Input):
    start: Point
    end: Point
    mode: Mode = "walking"


@router.post("/maps/route")
def leg(data: Leg):
    return directions(
        (data.start.lat, data.start.lon), (data.end.lat, data.end.lon), data.mode
    )
