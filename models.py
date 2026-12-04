from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


class IngredientCategory(str, Enum):
    vegetable = "蔬菜"
    meat = "肉禽"
    seafood = "水产"
    mushroom = "菌菇"
    dried = "干果/食材"


class MealType(str, Enum):
    meat_dish = "荤菜"
    vegetable_dish = "素菜"
    soup = "汤羹"
    staple = "主食"


class CookingMode(str, Enum):
    balanced = "balanced"
    soup_combo = "soup_combo"
    quick = "quick"
    seasonal_first = "seasonal_first"


class PriceLevel(str, Enum):
    under_20 = "20元内"
    between_20_35 = "20-35元"
    over_35 = "35元以上"


class VibeTag(str, Enum):
    quick = "快手解馋"
    light = "轻食减脂"
    rich = "重口下饭"
    avoid = "踩雷避坑"
    warm = "暖心暖胃"
    clean = "清淡舒服"


class IngredientItem(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    amount: str = Field(min_length=1, max_length=80)

    @field_validator("name", "amount", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class SeasonalIngredientResponse(BaseModel):
    id: int
    name: str
    category: IngredientCategory
    months: list[int]
    region: str
    tip: str


class RecipeResponse(BaseModel):
    id: int
    title: str
    meal_type: MealType
    cook_minutes: int
    servings: int
    ingredients: list[IngredientItem]
    steps: list[str]
    season_tags: list[str]
    seasonal_matches: list[str] = Field(default_factory=list)


class RecipeSlotResponse(BaseModel):
    role: str
    recipe_id: int
    is_fallback: bool = False
    fallback_reason: Optional[str] = None


class CookingRecommendationResponse(BaseModel):
    month: int
    recipes: list[RecipeResponse]
    message: str
    mode: CookingMode = CookingMode.balanced
    slots: list[RecipeSlotResponse] = Field(default_factory=list)
    degradations: list[str] = Field(default_factory=list)
    exclusions_reset: bool = False


def _normalize_months(months: Optional[list[int]]) -> Optional[list[int]]:
    if months is None:
        return None
    if not months or any(month < 1 or month > 12 for month in months):
        raise ValueError("适用月份必须是 1 到 12 之间的非空整数列表")
    return sorted(set(months))


class AdminIngredientCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    category: IngredientCategory
    months: list[int] = Field(min_length=1)
    region: str = Field(default="通用", max_length=80)
    tip: str = Field(default="", max_length=500)

    @field_validator("name", "region", "tip", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("months")
    @classmethod
    def normalize_months(cls, value: list[int]) -> list[int]:
        normalized = _normalize_months(value)
        assert normalized is not None
        return normalized


class AdminIngredientUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    category: Optional[IngredientCategory] = None
    months: Optional[list[int]] = Field(default=None, min_length=1)
    region: Optional[str] = Field(default=None, max_length=80)
    tip: Optional[str] = Field(default=None, max_length=500)

    @field_validator("name", "region", "tip", mode="before")
    @classmethod
    def strip_optional_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("months")
    @classmethod
    def normalize_optional_months(cls, value: Optional[list[int]]) -> Optional[list[int]]:
        return _normalize_months(value)


class AdminIngredientResponse(BaseModel):
    id: int
    name: str
    category: IngredientCategory
    months: list[int]
    region: str
    tip: str


class AdminIngredientListResponse(BaseModel):
    items: list[AdminIngredientResponse]
    total: int


class AdminRecipeCreate(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    meal_type: MealType
    cook_minutes: int = Field(gt=0, le=1440)
    servings: int = Field(default=2, gt=0, le=100)
    ingredients: list[IngredientItem] = Field(min_length=1, max_length=50)
    steps: list[str] = Field(min_length=1, max_length=50)
    season_tags: str = Field(default="", max_length=200)

    @field_validator("title", "season_tags", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("steps")
    @classmethod
    def validate_steps(cls, value: list[str]) -> list[str]:
        steps = [step.strip() for step in value]
        if any(not step for step in steps):
            raise ValueError("做法步骤不能包含空内容")
        return steps


class AdminRecipeResponse(BaseModel):
    id: int
    title: str
    meal_type: MealType
    cook_minutes: int
    servings: int
    ingredients: list[IngredientItem]
    steps: list[str]
    season_tags: str


class AdminRecipeListResponse(BaseModel):
    items: list[AdminRecipeResponse]
    total: int


class AdminTakeoutPlaceCreate(BaseModel):
    shop_name: str = Field(min_length=1, max_length=80)
    signature_dish: str = Field(min_length=1, max_length=80)
    price_level: PriceLevel
    vibe_tag: VibeTag
    note: str = Field(default="", max_length=300)
    is_avoid: Literal[0, 1] = 0
    last_ordered_at: Optional[date] = None

    @field_validator("shop_name", "signature_dish", "note", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class AdminTakeoutPlaceResponse(BaseModel):
    id: int
    shop_name: str
    signature_dish: str
    price_level: PriceLevel
    vibe_tag: VibeTag
    note: str
    is_avoid: int
    last_ordered_at: Optional[date]


class AdminTakeoutPlaceListResponse(BaseModel):
    items: list[AdminTakeoutPlaceResponse]
    total: int


class ShoppingListRequest(BaseModel):
    recipe_ids: list[int] = Field(min_length=1, max_length=30)

    @field_validator("recipe_ids")
    @classmethod
    def validate_recipe_ids(cls, value: list[int]) -> list[int]:
        if any(recipe_id <= 0 for recipe_id in value):
            raise ValueError("菜谱 ID 必须为正整数")
        return value


class ShoppingListItem(BaseModel):
    name: str
    amount: str
    recipe_names: list[str]


class ShoppingListResponse(BaseModel):
    items: list[ShoppingListItem]
    recipe_count: int
    total_distinct: int
    recipe_titles: list[str]


class TakeoutPlaceCreate(BaseModel):
    shop_name: str = Field(min_length=1, max_length=80)
    signature_dish: str = Field(min_length=1, max_length=80)
    price_level: PriceLevel
    vibe_tag: VibeTag = VibeTag.quick
    note: str = Field(default="", max_length=300)
    is_avoid: bool = False
    last_ordered_at: Optional[date] = None

    @field_validator("shop_name", "signature_dish", "note", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class TakeoutPlaceUpdate(BaseModel):
    shop_name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    signature_dish: Optional[str] = Field(default=None, min_length=1, max_length=80)
    price_level: Optional[PriceLevel] = None
    vibe_tag: Optional[VibeTag] = None
    note: Optional[str] = Field(default=None, max_length=300)
    is_avoid: Optional[bool] = None
    last_ordered_at: Optional[date] = None

    @field_validator("shop_name", "signature_dish", "note", mode="before")
    @classmethod
    def strip_optional_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class TakeoutPlaceResponse(BaseModel):
    id: int
    shop_name: str
    signature_dish: str
    price_level: PriceLevel
    vibe_tag: VibeTag
    note: str
    is_avoid: bool
    last_ordered_at: Optional[date]


class TakeoutRecommendationResponse(BaseModel):
    recommendation: Optional[TakeoutPlaceResponse]
    reason: str
    cooldown_relaxed: bool
    cooldown_days: int
    message: str


class TakeoutOrderedResponse(BaseModel):
    message: str
    place: TakeoutPlaceResponse


class MessageResponse(BaseModel):
    message: str
