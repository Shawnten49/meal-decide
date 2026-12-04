from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from database import get_connection
from models import (
    MessageResponse,
    PriceLevel,
    TakeoutOrderedResponse,
    TakeoutPlaceCreate,
    TakeoutPlaceResponse,
    TakeoutPlaceUpdate,
    TakeoutRecommendationResponse,
    VibeTag,
)


router = APIRouter(prefix="/api/takeout", tags=["takeout"])


def _parse_ids(raw_ids: Optional[str]) -> set[int]:
    if not raw_ids:
        return set()

    parsed: set[int] = set()
    for raw_id in raw_ids.split(","):
        raw_id = raw_id.strip()
        if not raw_id:
            continue
        if not raw_id.isdigit():
            raise HTTPException(status_code=422, detail="exclude_ids 必须是逗号分隔的正整数")
        value = int(raw_id)
        if value > 0:
            parsed.add(value)
    return parsed


def _row_to_place(row: Any) -> TakeoutPlaceResponse:
    return TakeoutPlaceResponse(
        id=row["id"],
        shop_name=row["shop_name"],
        signature_dish=row["signature_dish"],
        price_level=row["price_level"],
        vibe_tag=row["vibe_tag"],
        note=row["note"],
        is_avoid=bool(row["is_avoid"]),
        last_ordered_at=row["last_ordered_at"],
    )


def _get_place_or_404(place_id: int) -> Any:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM takeout_places WHERE id = ?",
            (place_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="外卖店铺不存在")
    return row


def _was_ordered_recently(place: dict[str, Any], cutoff: date) -> bool:
    raw_date = place["last_ordered_at"]
    if not raw_date:
        return False
    try:
        return date.fromisoformat(raw_date) > cutoff
    except ValueError:
        return False


def _recommendation_reason(place: dict[str, Any], cooldown_days: int) -> str:
    reason_parts = [f"人均预算 {place['price_level']}，口味是{place['vibe_tag']}"]
    if place["last_ordered_at"]:
        try:
            days_since = (date.today() - date.fromisoformat(place["last_ordered_at"])).days
            if days_since >= cooldown_days:
                reason_parts.append(f"距上次下单已有 {days_since} 天，可以重新宠幸")
        except ValueError:
            pass
    if place["note"]:
        reason_parts.append(place["note"].rstrip("。.!！ "))
    return "；".join(reason_parts) + "。"


@router.get("/recommend", response_model=TakeoutRecommendationResponse)
async def recommend_takeout(
    price_level: Optional[PriceLevel] = None,
    vibe_tag: Optional[VibeTag] = None,
    cooldown_days: int = Query(default=5, ge=0, le=365),
    exclude_ids: Optional[str] = Query(default=None),
):
    excluded = _parse_ids(exclude_ids)
    cutoff = date.today() - timedelta(days=cooldown_days)

    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM takeout_places WHERE is_avoid = 0 ORDER BY id"
        ).fetchall()

    candidates = []
    for row in rows:
        place = dict(row)
        if price_level and place["price_level"] != price_level.value:
            continue
        if vibe_tag and place["vibe_tag"] != vibe_tag.value:
            continue
        candidates.append(place)

    if not candidates:
        return TakeoutRecommendationResponse(
            recommendation=None,
            reason="",
            cooldown_relaxed=False,
            cooldown_days=cooldown_days,
            message="当前预算和口味下没有可推荐店铺，试着放宽一个筛选项。",
        )

    eligible = [
        place for place in candidates if not _was_ordered_recently(place, cutoff)
    ]
    eligible_unexcluded = [
        place for place in eligible if place["id"] not in excluded
    ]
    cooldown_relaxed = False

    if eligible_unexcluded:
        pool = eligible_unexcluded
        message = "已避开踩雷店和冷却期内吃过的店。"
    else:
        cooldown_relaxed = True
        pool_without_cooldown = [
            place for place in candidates if place["id"] not in excluded
        ]
        if pool_without_cooldown:
            pool = pool_without_cooldown
            message = "符合筛选的店铺都在冷却期，已临时放宽冷却期；踩雷店仍被排除。"
        else:
            pool = candidates
            message = "候选店铺已经全部看过了，已重新洗牌；踩雷店仍被排除。"

    selected = random.choice(pool)
    return TakeoutRecommendationResponse(
        recommendation=_row_to_place(selected),
        reason=_recommendation_reason(selected, cooldown_days),
        cooldown_relaxed=cooldown_relaxed,
        cooldown_days=cooldown_days,
        message=message,
    )


@router.get("/places", response_model=list[TakeoutPlaceResponse])
async def list_places():
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM takeout_places
            ORDER BY is_avoid ASC, last_ordered_at IS NULL DESC, last_ordered_at DESC, id DESC
            """
        ).fetchall()
    return [_row_to_place(row) for row in rows]


@router.post("/places", response_model=TakeoutPlaceResponse, status_code=201)
async def create_place(payload: TakeoutPlaceCreate, response: Response):
    values = (
        payload.shop_name,
        payload.signature_dish,
        payload.price_level.value,
        payload.vibe_tag.value,
        payload.note,
        int(payload.is_avoid),
        payload.last_ordered_at.isoformat() if payload.last_ordered_at else None,
    )
    try:
        with get_connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO takeout_places (
                    shop_name, signature_dish, price_level, vibe_tag,
                    note, is_avoid, last_ordered_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                values,
            )
            place_id = cursor.lastrowid
            row = conn.execute(
                "SELECT * FROM takeout_places WHERE id = ?",
                (place_id,),
            ).fetchone()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail="同一店铺和必点菜已经存在，无需重复添加",
        ) from exc

    response.headers["Location"] = f"/api/takeout/places/{place_id}"
    return _row_to_place(row)


@router.patch("/places/{place_id}/ordered", response_model=TakeoutOrderedResponse)
async def mark_place_ordered(place_id: int):
    today = date.today().isoformat()
    with get_connection() as conn:
        cursor = conn.execute(
            "UPDATE takeout_places SET last_ordered_at = ? WHERE id = ?",
            (today, place_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="外卖店铺不存在")
        row = conn.execute(
            "SELECT * FROM takeout_places WHERE id = ?",
            (place_id,),
        ).fetchone()

    return TakeoutOrderedResponse(
        message="已记入今日已吃，冷却期从今天开始计算。",
        place=_row_to_place(row),
    )


@router.patch("/places/{place_id}", response_model=TakeoutPlaceResponse)
async def update_place(place_id: int, payload: TakeoutPlaceUpdate):
    current = _get_place_or_404(place_id)
    updates = payload.model_dump(exclude_unset=True)
    merged = dict(current)
    for key, value in updates.items():
        if key in {"price_level", "vibe_tag"} and value is not None:
            merged[key] = value.value
        elif key == "last_ordered_at":
            merged[key] = value.isoformat() if value else None
        elif key == "is_avoid" and value is not None:
            merged[key] = int(value)
        elif value is not None:
            merged[key] = value

    try:
        with get_connection() as conn:
            conn.execute(
                """
                UPDATE takeout_places
                SET shop_name = ?, signature_dish = ?, price_level = ?,
                    vibe_tag = ?, note = ?, is_avoid = ?, last_ordered_at = ?
                WHERE id = ?
                """,
                (
                    merged["shop_name"],
                    merged["signature_dish"],
                    merged["price_level"],
                    merged["vibe_tag"],
                    merged["note"],
                    merged["is_avoid"],
                    merged["last_ordered_at"],
                    place_id,
                ),
            )
            row = conn.execute(
                "SELECT * FROM takeout_places WHERE id = ?",
                (place_id,),
            ).fetchone()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail="修改后的店铺名和必点菜与已有记录重复",
        ) from exc
    return _row_to_place(row)


@router.delete("/places/{place_id}", response_model=MessageResponse)
async def delete_place(place_id: int):
    with get_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM takeout_places WHERE id = ?",
            (place_id,),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="外卖店铺不存在")
    return MessageResponse(message="店铺已从你的外卖库中删除。")
