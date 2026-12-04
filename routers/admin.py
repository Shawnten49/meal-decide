from __future__ import annotations

import json
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query

from database import DatabaseAdapter, DatabaseIntegrityError, get_db
from models import (
    AdminIngredientCreate,
    AdminIngredientListResponse,
    AdminIngredientResponse,
    AdminIngredientUpdate,
    AdminRecipeCreate,
    AdminRecipeListResponse,
    AdminRecipeResponse,
    AdminTakeoutPlaceCreate,
    AdminTakeoutPlaceListResponse,
    AdminTakeoutPlaceResponse,
    IngredientCategory,
    MealType,
    MessageResponse,
    PriceLevel,
    VibeTag,
)


router = APIRouter(prefix="/api/admin", tags=["admin"])


def _load_json_list(value: str) -> list[Any]:
    parsed = json.loads(value)
    return parsed if isinstance(parsed, list) else []


def _ingredient_response(row: Any) -> AdminIngredientResponse:
    return AdminIngredientResponse(
        id=row["id"],
        name=row["name"],
        category=row["category"],
        months=_load_json_list(row["months"]),
        region=row["region"],
        tip=row["tip"],
    )


def _recipe_response(row: Any) -> AdminRecipeResponse:
    return AdminRecipeResponse(
        id=row["id"],
        title=row["title"],
        meal_type=row["meal_type"],
        cook_minutes=row["cook_minutes"],
        servings=row["servings"],
        ingredients=_load_json_list(row["ingredients_json"]),
        steps=_load_json_list(row["steps_json"]),
        season_tags=row["season_tags"],
    )


def _takeout_response(row: Any) -> AdminTakeoutPlaceResponse:
    return AdminTakeoutPlaceResponse(
        id=row["id"],
        shop_name=row["shop_name"],
        signature_dish=row["signature_dish"],
        price_level=row["price_level"],
        vibe_tag=row["vibe_tag"],
        note=row["note"],
        is_avoid=row["is_avoid"],
        last_ordered_at=row["last_ordered_at"],
    )


async def _ingredient_row_or_404(
    db: DatabaseAdapter,
    item_id: int,
) -> dict[str, Any]:
    row = await db.fetch_one(
        "SELECT * FROM seasonal_ingredients WHERE id = ?",
        (item_id,),
    )
    if row is None:
        raise HTTPException(status_code=404, detail="当季食材不存在")
    return row


async def _recipe_row_or_404(
    db: DatabaseAdapter,
    recipe_id: int,
) -> dict[str, Any]:
    row = await db.fetch_one(
        "SELECT * FROM recipes WHERE id = ?",
        (recipe_id,),
    )
    if row is None:
        raise HTTPException(status_code=404, detail="菜谱不存在")
    return row


async def _takeout_row_or_404(
    db: DatabaseAdapter,
    place_id: int,
) -> dict[str, Any]:
    row = await db.fetch_one(
        "SELECT * FROM takeout_places WHERE id = ?",
        (place_id,),
    )
    if row is None:
        raise HTTPException(status_code=404, detail="外卖店铺不存在")
    return row


@router.get("/ingredients", response_model=AdminIngredientListResponse)
async def list_ingredients(
    db: DatabaseAdapter = Depends(get_db),
    q: Optional[str] = Query(default=None, max_length=100),
    category: Optional[IngredientCategory] = None,
    month: Optional[int] = Query(default=None, ge=1, le=12),
):
    query_text = q.strip().casefold() if q else ""
    rows = await db.fetch_all(
        """
        SELECT * FROM seasonal_ingredients
        ORDER BY category ASC, name ASC, id ASC
        """
    )

    items = []
    for row in rows:
        months = _load_json_list(row["months"])
        if category is not None and row["category"] != category.value:
            continue
        if month is not None and month not in months:
            continue
        searchable = f"{row['name']} {row['tip']}".casefold()
        if query_text and query_text not in searchable:
            continue
        items.append(_ingredient_response(row))
    return AdminIngredientListResponse(items=items, total=len(items))


@router.post(
    "/ingredients",
    response_model=AdminIngredientResponse,
    status_code=201,
)
async def create_ingredient(
    payload: AdminIngredientCreate,
    db: DatabaseAdapter = Depends(get_db),
):
    values = (
        payload.name,
        payload.category.value,
        json.dumps(payload.months, ensure_ascii=False),
        payload.region or "通用",
        payload.tip,
    )
    try:
        result = await db.execute(
            """
            INSERT INTO seasonal_ingredients (name, category, months, region, tip)
            VALUES (?, ?, ?, ?, ?)
            """,
            values,
        )
        row = await db.fetch_one(
            "SELECT * FROM seasonal_ingredients WHERE id = ?",
            (result.last_row_id,),
        )
    except DatabaseIntegrityError as exc:
        raise HTTPException(status_code=409, detail="该食材名称已存在") from exc
    return _ingredient_response(row)


@router.put("/ingredients/{item_id}", response_model=AdminIngredientResponse)
async def update_ingredient(
    payload: AdminIngredientUpdate,
    item_id: int = Path(ge=1),
    db: DatabaseAdapter = Depends(get_db),
):
    current = await _ingredient_row_or_404(db, item_id)
    updates = payload.model_dump(exclude_unset=True)
    merged = dict(current)
    for key, value in updates.items():
        if key == "category" and value is not None:
            merged[key] = value.value
        elif key == "months" and value is not None:
            merged[key] = json.dumps(value, ensure_ascii=False)
        elif value is not None:
            merged[key] = value

    try:
        await db.execute(
            """
            UPDATE seasonal_ingredients
            SET name = ?, category = ?, months = ?, region = ?, tip = ?
            WHERE id = ?
            """,
            (
                merged["name"],
                merged["category"],
                merged["months"],
                merged["region"],
                merged["tip"],
                item_id,
            ),
        )
        row = await db.fetch_one(
            "SELECT * FROM seasonal_ingredients WHERE id = ?",
            (item_id,),
        )
    except DatabaseIntegrityError as exc:
        raise HTTPException(status_code=409, detail="该食材名称已存在") from exc
    return _ingredient_response(row)


@router.delete("/ingredients/{item_id}", response_model=MessageResponse)
async def delete_ingredient(
    item_id: int = Path(ge=1),
    db: DatabaseAdapter = Depends(get_db),
):
    current = await _ingredient_row_or_404(db, item_id)
    await db.execute(
        "DELETE FROM seasonal_ingredients WHERE id = ?",
        (item_id,),
    )
    return MessageResponse(message=f"已删除食材【{current['name']}】")


@router.get("/recipes", response_model=AdminRecipeListResponse)
async def list_recipes(
    db: DatabaseAdapter = Depends(get_db),
    q: Optional[str] = Query(default=None, max_length=100),
    meal_type: Optional[MealType] = None,
    max_minutes: Optional[int] = Query(default=None, ge=1, le=1440),
):
    query_text = q.strip().casefold() if q else ""
    rows = await db.fetch_all(
        "SELECT * FROM recipes ORDER BY title ASC, id ASC"
    )

    items = []
    for row in rows:
        if meal_type is not None and row["meal_type"] != meal_type.value:
            continue
        if max_minutes is not None and row["cook_minutes"] > max_minutes:
            continue
        searchable = (
            f"{row['title']} {row['ingredients_json']} {row['season_tags']}"
        ).casefold()
        if query_text and query_text not in searchable:
            continue
        items.append(_recipe_response(row))
    return AdminRecipeListResponse(items=items, total=len(items))


@router.post("/recipes", response_model=AdminRecipeResponse, status_code=201)
async def create_recipe(
    payload: AdminRecipeCreate,
    db: DatabaseAdapter = Depends(get_db),
):
    values = (
        payload.title,
        payload.meal_type.value,
        payload.cook_minutes,
        payload.servings,
        json.dumps(
            [ingredient.model_dump() for ingredient in payload.ingredients],
            ensure_ascii=False,
        ),
        json.dumps(payload.steps, ensure_ascii=False),
        payload.season_tags,
    )
    try:
        result = await db.execute(
            """
            INSERT INTO recipes (
                title, meal_type, cook_minutes, servings,
                ingredients_json, steps_json, season_tags
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            values,
        )
        row = await db.fetch_one(
            "SELECT * FROM recipes WHERE id = ?",
            (result.last_row_id,),
        )
    except DatabaseIntegrityError as exc:
        raise HTTPException(status_code=409, detail="该菜谱名称已存在") from exc
    return _recipe_response(row)


@router.put("/recipes/{recipe_id}", response_model=AdminRecipeResponse)
async def update_recipe(
    payload: AdminRecipeCreate,
    recipe_id: int = Path(ge=1),
    db: DatabaseAdapter = Depends(get_db),
):
    await _recipe_row_or_404(db, recipe_id)
    values = (
        payload.title,
        payload.meal_type.value,
        payload.cook_minutes,
        payload.servings,
        json.dumps(
            [ingredient.model_dump() for ingredient in payload.ingredients],
            ensure_ascii=False,
        ),
        json.dumps(payload.steps, ensure_ascii=False),
        payload.season_tags,
        recipe_id,
    )
    try:
        await db.execute(
            """
            UPDATE recipes
            SET title = ?, meal_type = ?, cook_minutes = ?, servings = ?,
                ingredients_json = ?, steps_json = ?, season_tags = ?
            WHERE id = ?
            """,
            values,
        )
        row = await db.fetch_one(
            "SELECT * FROM recipes WHERE id = ?",
            (recipe_id,),
        )
    except DatabaseIntegrityError as exc:
        raise HTTPException(status_code=409, detail="该菜谱名称已存在") from exc
    return _recipe_response(row)


@router.delete("/recipes/{recipe_id}", response_model=MessageResponse)
async def delete_recipe(
    recipe_id: int = Path(ge=1),
    db: DatabaseAdapter = Depends(get_db),
):
    current = await _recipe_row_or_404(db, recipe_id)
    await db.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
    return MessageResponse(message=f"已删除菜谱【{current['title']}】")


@router.get("/takeout", response_model=AdminTakeoutPlaceListResponse)
async def list_takeout_places(
    db: DatabaseAdapter = Depends(get_db),
    q: Optional[str] = Query(default=None, max_length=100),
    price_level: Optional[PriceLevel] = None,
    vibe_tag: Optional[VibeTag] = None,
    is_avoid: Optional[int] = Query(default=None, ge=0, le=1),
):
    query_text = q.strip().casefold() if q else ""
    rows = await db.fetch_all(
        "SELECT * FROM takeout_places ORDER BY id DESC"
    )

    items = []
    for row in rows:
        if price_level is not None and row["price_level"] != price_level.value:
            continue
        if vibe_tag is not None and row["vibe_tag"] != vibe_tag.value:
            continue
        if is_avoid is not None and row["is_avoid"] != is_avoid:
            continue
        searchable = (
            f"{row['shop_name']} {row['signature_dish']} {row['note']}"
        ).casefold()
        if query_text and query_text not in searchable:
            continue
        items.append(_takeout_response(row))
    return AdminTakeoutPlaceListResponse(items=items, total=len(items))


@router.post(
    "/takeout",
    response_model=AdminTakeoutPlaceResponse,
    status_code=201,
)
async def create_takeout_place(
    payload: AdminTakeoutPlaceCreate,
    db: DatabaseAdapter = Depends(get_db),
):
    values = (
        payload.shop_name,
        payload.signature_dish,
        payload.price_level.value,
        payload.vibe_tag.value,
        payload.note,
        payload.is_avoid,
        payload.last_ordered_at.isoformat() if payload.last_ordered_at else None,
    )
    try:
        result = await db.execute(
            """
            INSERT INTO takeout_places (
                shop_name, signature_dish, price_level, vibe_tag,
                note, is_avoid, last_ordered_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            values,
        )
        row = await db.fetch_one(
            "SELECT * FROM takeout_places WHERE id = ?",
            (result.last_row_id,),
        )
    except DatabaseIntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail="相同店铺和必点菜已存在",
        ) from exc
    return _takeout_response(row)


@router.put("/takeout/{place_id}", response_model=AdminTakeoutPlaceResponse)
async def update_takeout_place(
    payload: AdminTakeoutPlaceCreate,
    place_id: int = Path(ge=1),
    db: DatabaseAdapter = Depends(get_db),
):
    await _takeout_row_or_404(db, place_id)
    values = (
        payload.shop_name,
        payload.signature_dish,
        payload.price_level.value,
        payload.vibe_tag.value,
        payload.note,
        payload.is_avoid,
        payload.last_ordered_at.isoformat() if payload.last_ordered_at else None,
        place_id,
    )
    try:
        await db.execute(
            """
            UPDATE takeout_places
            SET shop_name = ?, signature_dish = ?, price_level = ?,
                vibe_tag = ?, note = ?, is_avoid = ?, last_ordered_at = ?
            WHERE id = ?
            """,
            values,
        )
        row = await db.fetch_one(
            "SELECT * FROM takeout_places WHERE id = ?",
            (place_id,),
        )
    except DatabaseIntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail="相同店铺和必点菜已存在",
        ) from exc
    return _takeout_response(row)


@router.delete("/takeout/{place_id}", response_model=MessageResponse)
async def delete_takeout_place(
    place_id: int = Path(ge=1),
    db: DatabaseAdapter = Depends(get_db),
):
    current = await _takeout_row_or_404(db, place_id)
    await db.execute("DELETE FROM takeout_places WHERE id = ?", (place_id,))
    return MessageResponse(message=f"已删除外卖店【{current['shop_name']}】")
