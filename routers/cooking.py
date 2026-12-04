from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query

from database import get_connection
from models import (
    CookingMode,
    CookingRecommendationResponse,
    RecipeResponse,
    RecipeSlotResponse,
    SeasonalIngredientResponse,
    ShoppingListItem,
    ShoppingListRequest,
    ShoppingListResponse,
)


router = APIRouter(prefix="/api/cooking", tags=["cooking"])

_AMOUNT_PATTERN = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(.*?)\s*$")
_UNIT_ALIASES = {
    "g": ("g", 1.0),
    "克": ("g", 1.0),
    "kg": ("g", 1000.0),
    "千克": ("g", 1000.0),
    "ml": ("ml", 1.0),
    "毫升": ("ml", 1.0),
    "l": ("ml", 1000.0),
    "升": ("ml", 1000.0),
}


@dataclass
class RecipeCandidate:
    row: Any
    recipe: RecipeResponse
    seasonal_matches: list[str]


@dataclass
class SelectedRecipe:
    candidate: RecipeCandidate
    role: str
    is_fallback: bool
    fallback_reason: Optional[str]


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


def _load_json_list(value: str) -> list[Any]:
    parsed = json.loads(value)
    return parsed if isinstance(parsed, list) else []


def _row_to_recipe(
    row: Any,
    seasonal_matches: Optional[list[str]] = None,
) -> RecipeResponse:
    ingredients = _load_json_list(row["ingredients_json"])
    steps = _load_json_list(row["steps_json"])
    season_tags = [tag.strip() for tag in row["season_tags"].split(",") if tag.strip()]
    return RecipeResponse(
        id=row["id"],
        title=row["title"],
        meal_type=row["meal_type"],
        cook_minutes=row["cook_minutes"],
        servings=row["servings"],
        ingredients=ingredients,
        steps=steps,
        season_tags=season_tags,
        seasonal_matches=seasonal_matches or [],
    )


def _seasonal_names_for_month(month: int) -> set[str]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT name, months FROM seasonal_ingredients ORDER BY id"
        ).fetchall()

    names: set[str] = set()
    for row in rows:
        if month in _load_json_list(row["months"]):
            names.add(row["name"])
    return names


def _build_candidates(
    rows: list[Any],
    ingredient: Optional[str],
) -> list[RecipeCandidate]:
    candidates: list[RecipeCandidate] = []

    for row in rows:
        recipe = _row_to_recipe(row)
        recipe_ingredient_names = {item.name for item in recipe.ingredients}
        if ingredient and ingredient not in recipe_ingredient_names:
            continue
        candidates.append(RecipeCandidate(row=row, recipe=recipe, seasonal_matches=[]))
    return candidates


def _add_degradation(degradations: list[str], message: str) -> None:
    if message not in degradations:
        degradations.append(message)


def _ordered_pool(
    candidates: list[RecipeCandidate],
    prefer_seasonal: bool,
) -> list[RecipeCandidate]:
    pool = list(candidates)
    if not prefer_seasonal:
        random.shuffle(pool)
        return pool

    seasonal = [candidate for candidate in pool if candidate.seasonal_matches]
    rest = [candidate for candidate in pool if not candidate.seasonal_matches]
    random.shuffle(seasonal)
    random.shuffle(rest)
    return seasonal + rest


def _candidate_tiers(
    time_limit: Optional[int],
    require_seasonal: bool,
    excluded: set[int],
) -> list[tuple[Optional[int], bool, bool, Optional[str]]]:
    tiers: list[tuple[Optional[int], bool, bool, Optional[str]]] = [
        (time_limit, require_seasonal, False, None)
    ]
    if time_limit is not None:
        tiers.append(
            (
                None,
                require_seasonal,
                False,
                "15 分钟内候选不足，已放宽耗时限制补齐"
                if time_limit == 15
                else "符合耗时条件的菜不够，已放宽耗时限制补齐",
            )
        )
    if require_seasonal:
        tiers.append((None, False, False, "当季候选不足，已放宽当季限制补齐"))
    if excluded:
        tiers.append((None, False, True, "已放宽「换一批」排除条件补齐"))
    return tiers


def _pick_from_pool(
    candidates: list[RecipeCandidate],
    chosen_ids: set[int],
    time_limit: Optional[int],
    require_seasonal: bool,
    excluded: set[int],
    allow_excluded: bool,
    prefer_seasonal: bool,
) -> list[RecipeCandidate]:
    pool = [
        candidate
        for candidate in candidates
        if candidate.recipe.id not in chosen_ids
        and (time_limit is None or candidate.recipe.cook_minutes <= time_limit)
        and (not require_seasonal or bool(candidate.seasonal_matches))
        and (allow_excluded or candidate.recipe.id not in excluded)
    ]
    return _ordered_pool(pool, prefer_seasonal)


def _pick_slot(
    candidates: list[RecipeCandidate],
    chosen_ids: set[int],
    role: str,
    allowed_meal_types: Optional[set[str]],
    time_limit: Optional[int],
    require_seasonal: bool,
    excluded: set[int],
    prefer_seasonal: bool,
    degradations: list[str],
) -> Optional[SelectedRecipe]:
    typed_candidates = candidates
    if allowed_meal_types is not None:
        typed_candidates = [
            candidate
            for candidate in candidates
            if candidate.recipe.meal_type.value in allowed_meal_types
        ]

    reasons: list[str] = []
    for tier_limit, tier_seasonal, allow_excluded, reason in _candidate_tiers(
        time_limit=time_limit,
        require_seasonal=require_seasonal,
        excluded=excluded,
    ):
        pool = _pick_from_pool(
            candidates=typed_candidates,
            chosen_ids=chosen_ids,
            time_limit=tier_limit,
            require_seasonal=tier_seasonal,
            excluded=excluded,
            allow_excluded=allow_excluded,
            prefer_seasonal=prefer_seasonal,
        )
        if not pool:
            continue
        if reason:
            reasons.append(reason)
            _add_degradation(degradations, reason)
        return SelectedRecipe(
            candidate=pool[0],
            role=role,
            is_fallback=bool(reasons),
            fallback_reason="；".join(reasons) if reasons else None,
        )

    if allowed_meal_types is not None:
        fill_reason = f"{role}候选不足，已从剩余菜谱补位"
        _add_degradation(degradations, fill_reason)
        reasons.append(fill_reason)
        for tier_limit, tier_seasonal, allow_excluded, reason in _candidate_tiers(
            time_limit=time_limit,
            require_seasonal=require_seasonal,
            excluded=excluded,
        ):
            pool = _pick_from_pool(
                candidates=candidates,
                chosen_ids=chosen_ids,
                time_limit=tier_limit,
                require_seasonal=tier_seasonal,
                excluded=excluded,
                allow_excluded=allow_excluded,
                prefer_seasonal=prefer_seasonal,
            )
            if not pool:
                continue
            if reason:
                reasons.append(reason)
                _add_degradation(degradations, reason)
            return SelectedRecipe(
                candidate=pool[0],
                role=role,
                is_fallback=True,
                fallback_reason="；".join(dict.fromkeys(reasons)),
            )

    return None


def _slot_specs(mode: CookingMode) -> list[tuple[str, Optional[set[str]]]]:
    if mode == CookingMode.soup_combo:
        return [
            ("荤菜", {"荤菜"}),
            ("素菜", {"素菜"}),
            ("汤羹", {"汤羹"}),
        ]
    return [
        ("素菜", {"素菜"}),
        ("荤菜", {"荤菜"}),
        ("随机搭配", None),
    ]


def _mode_time_limit(
    mode: CookingMode,
    max_minutes: Optional[int],
) -> Optional[int]:
    if mode != CookingMode.quick:
        return max_minutes
    if max_minutes is None:
        return 15
    return min(max_minutes, 15)


def _mode_summary(mode: CookingMode) -> str:
    summaries = {
        CookingMode.balanced: "已搭配：1 道素菜、1 道荤菜，再随机补 1 道。",
        CookingMode.soup_combo: "已搭配：1 道荤菜、1 道素菜、1 道汤羹。",
        CookingMode.quick: "快手套餐优先选择 15 分钟内能完成的菜。",
        CookingMode.seasonal_first: "当季优先套餐会先找使用当月食材的菜。",
    }
    return summaries[mode]


@router.get("/seasonal", response_model=list[SeasonalIngredientResponse])
async def get_seasonal_ingredients(
    month: Optional[int] = Query(default=None, ge=1, le=12),
):
    selected_month = month or date.today().month
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, name, category, months, region, tip
            FROM seasonal_ingredients
            ORDER BY category, id
            """
        ).fetchall()

    results = []
    for row in rows:
        months = _load_json_list(row["months"])
        if selected_month not in months:
            continue
        results.append(
            SeasonalIngredientResponse(
                id=row["id"],
                name=row["name"],
                category=row["category"],
                months=months,
                region=row["region"],
                tip=row["tip"],
            )
        )
    return results


@router.get("/recommend", response_model=CookingRecommendationResponse)
async def recommend_recipes(
    month: Optional[int] = Query(default=None, ge=1, le=12),
    mode: CookingMode = Query(default=CookingMode.balanced),
    max_minutes: Optional[int] = Query(default=None, ge=1, le=360),
    prefer_seasonal: bool = True,
    exclude_ids: Optional[str] = Query(default=None),
    ingredient: Optional[str] = Query(default=None, max_length=30),
):
    selected_month = month or date.today().month
    excluded = _parse_ids(exclude_ids)
    ingredient = ingredient.strip() if ingredient else None

    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM recipes ORDER BY id").fetchall()

    seasonal_names = _seasonal_names_for_month(selected_month)
    candidates = _build_candidates(rows=rows, ingredient=ingredient)
    for candidate in candidates:
        matches = [
            item.name
            for item in candidate.recipe.ingredients
            if item.name in seasonal_names
        ]
        candidate.seasonal_matches = matches
        candidate.recipe = candidate.recipe.model_copy(
            update={"seasonal_matches": matches}
        )

    if not candidates:
        filter_text = f"含「{ingredient}」的" if ingredient else ""
        return CookingRecommendationResponse(
            month=selected_month,
            mode=mode,
            recipes=[],
            message=f"暂时没有找到{filter_text}符合条件的菜谱，试试放宽耗时条件。",
            slots=[],
            degradations=[],
            exclusions_reset=False,
        )

    time_limit = _mode_time_limit(mode, max_minutes)
    strict_seasonal = mode == CookingMode.seasonal_first
    seasonal_priority = mode == CookingMode.seasonal_first or prefer_seasonal
    chosen_ids: set[int] = set()
    selected_slots: list[SelectedRecipe] = []
    degradations: list[str] = []

    for role, allowed_meal_types in _slot_specs(mode):
        selection = _pick_slot(
            candidates=candidates,
            chosen_ids=chosen_ids,
            role=role,
            allowed_meal_types=allowed_meal_types,
            time_limit=time_limit,
            require_seasonal=strict_seasonal,
            excluded=excluded,
            prefer_seasonal=seasonal_priority,
            degradations=degradations,
        )
        if selection is None:
            continue
        selected_slots.append(selection)
        chosen_ids.add(selection.candidate.recipe.id)

    recipes = [selection.candidate.recipe for selection in selected_slots]
    slots = [
        RecipeSlotResponse(
            role=selection.role,
            recipe_id=selection.candidate.recipe.id,
            is_fallback=selection.is_fallback,
            fallback_reason=selection.fallback_reason,
        )
        for selection in selected_slots
    ]
    reset_exclusions = any(recipe.id in excluded for recipe in recipes)

    message = _mode_summary(mode)
    if ingredient:
        message += f" 已限定包含「{ingredient}」的菜谱。"
    if degradations:
        message += " " + " ".join(degradations)
    if len(recipes) < 3:
        message += f" 当前只找到 {len(recipes)} 道符合条件的菜。"

    return CookingRecommendationResponse(
        month=selected_month,
        mode=mode,
        recipes=recipes,
        message=message,
        slots=slots,
        degradations=degradations,
        exclusions_reset=reset_exclusions,
    )


def _format_quantity(value: float) -> str:
    if value.is_integer():
        return str(int(value))
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _add_amount(state: dict[str, Any], amount: str) -> None:
    match = _AMOUNT_PATTERN.match(amount)
    if not match:
        text = amount.strip()
        if text and text not in state["free_text"]:
            state["free_text"].append(text)
        return

    quantity = float(match.group(1))
    raw_unit = match.group(2).strip()
    unit, multiplier = _UNIT_ALIASES.get(raw_unit, (raw_unit or "份", 1.0))
    key = f"count:{unit}" if unit not in {"g", "ml"} else f"measure:{unit}"
    if key not in state["quantities"]:
        state["quantities"][key] = {"unit": unit, "total": 0.0}
    state["quantities"][key]["total"] += quantity * multiplier


def _render_merged_amount(state: dict[str, Any]) -> str:
    parts = [
        f"{_format_quantity(item['total'])}{item['unit']}"
        for item in state["quantities"].values()
    ]
    parts.extend(state["free_text"])
    return " + ".join(parts) if parts else "按需"


@router.post("/shopping-list", response_model=ShoppingListResponse)
async def create_shopping_list(payload: ShoppingListRequest):
    unique_ids: list[int] = []
    for recipe_id in payload.recipe_ids:
        if recipe_id not in unique_ids:
            unique_ids.append(recipe_id)

    rows = []
    with get_connection() as conn:
        for recipe_id in unique_ids:
            row = conn.execute(
                "SELECT * FROM recipes WHERE id = ?",
                (recipe_id,),
            ).fetchone()
            if row is not None:
                rows.append(row)

    missing_ids = [
        recipe_id
        for recipe_id in unique_ids
        if all(row["id"] != recipe_id for row in rows)
    ]
    if missing_ids:
        missing_text = "、".join(str(recipe_id) for recipe_id in missing_ids)
        raise HTTPException(status_code=404, detail=f"菜谱不存在：{missing_text}")

    shopping_state: dict[str, dict[str, Any]] = {}
    for row in rows:
        for ingredient in _load_json_list(row["ingredients_json"]):
            name = str(ingredient.get("name", "")).strip()
            amount = str(ingredient.get("amount", "")).strip()
            if not name:
                continue
            if name not in shopping_state:
                shopping_state[name] = {
                    "quantities": {},
                    "free_text": [],
                    "recipe_names": [],
                }
            state = shopping_state[name]
            _add_amount(state, amount)
            if row["title"] not in state["recipe_names"]:
                state["recipe_names"].append(row["title"])

    items = [
        ShoppingListItem(
            name=name,
            amount=_render_merged_amount(state),
            recipe_names=state["recipe_names"],
        )
        for name, state in shopping_state.items()
    ]
    return ShoppingListResponse(
        items=items,
        recipe_count=len(rows),
        total_distinct=len(items),
        recipe_titles=[row["title"] for row in rows],
    )
