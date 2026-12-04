from __future__ import annotations

import json
import os
import sys
from abc import ABC, abstractmethod
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Annotated, Any, Iterator, Mapping, Sequence

from fastapi import Depends, Request


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("MEAL_DECIDE_DB", BASE_DIR / "meal_decide.db"))
SEED_DATA_PATH = BASE_DIR / "seed_data.json"
SCHEMA_PATH = BASE_DIR / "schema.sql"

SEASONAL_CATEGORIES = {"蔬菜", "肉禽", "水产", "菌菇", "干果/食材"}
MEAL_TYPES = {"荤菜", "素菜", "汤羹", "主食"}
PRICE_LEVELS = {"20元内", "20-35元", "35元以上"}
VIBE_TAGS = {"快手解馋", "轻食减脂", "重口下饭", "踩雷避坑", "暖心暖胃", "清淡舒服"}


def is_cloudflare_runtime() -> bool:
    return sys.platform == "emscripten" or "pyodide" in sys.modules


@dataclass(frozen=True)
class ExecuteResult:
    last_row_id: int | None
    rows_affected: int


class DatabaseIntegrityError(RuntimeError):
    """Backend-independent uniqueness or constraint violation."""


def _translate_integrity_error(exception: Exception) -> None:
    error_name = type(exception).__name__.casefold()
    message = str(exception).casefold()
    if (
        "integrityerror" in error_name
        or "unique constraint" in message
        or "constraint failed" in message
    ):
        raise DatabaseIntegrityError(str(exception)) from exception


class DatabaseAdapter(ABC):
    @abstractmethod
    async def fetch_all(
        self,
        query: str,
        params: Sequence[Any] = (),
    ) -> list[dict[str, Any]]:
        """Execute a query and return all rows as standard dictionaries."""

    @abstractmethod
    async def fetch_one(
        self,
        query: str,
        params: Sequence[Any] = (),
    ) -> dict[str, Any] | None:
        """Execute a query and return the first row, if present."""

    @abstractmethod
    async def execute(
        self,
        query: str,
        params: Sequence[Any] = (),
    ) -> ExecuteResult:
        """Execute a write statement and return insert/update metadata."""


class LocalSQLiteAdapter(DatabaseAdapter):
    def __init__(self, db_path: Path | str = DB_PATH):
        self.db_path = os.fspath(db_path)

    async def fetch_all(
        self,
        query: str,
        params: Sequence[Any] = (),
    ) -> list[dict[str, Any]]:
        import aiosqlite

        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        async with aiosqlite.connect(self.db_path, timeout=10) as conn:
            conn.row_factory = aiosqlite.Row
            await conn.execute("PRAGMA foreign_keys = ON;")
            cursor = await conn.execute(query, tuple(params))
            rows = await cursor.fetchall()
            await cursor.close()
            return [dict(row) for row in rows]

    async def fetch_one(
        self,
        query: str,
        params: Sequence[Any] = (),
    ) -> dict[str, Any] | None:
        import aiosqlite

        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        async with aiosqlite.connect(self.db_path, timeout=10) as conn:
            conn.row_factory = aiosqlite.Row
            await conn.execute("PRAGMA foreign_keys = ON;")
            cursor = await conn.execute(query, tuple(params))
            row = await cursor.fetchone()
            await cursor.close()
            return dict(row) if row is not None else None

    async def execute(
        self,
        query: str,
        params: Sequence[Any] = (),
    ) -> ExecuteResult:
        import aiosqlite

        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        try:
            async with aiosqlite.connect(self.db_path, timeout=10) as conn:
                await conn.execute("PRAGMA foreign_keys = ON;")
                cursor = await conn.execute(query, tuple(params))
                await conn.commit()
                result = ExecuteResult(
                    last_row_id=cursor.lastrowid,
                    rows_affected=max(cursor.rowcount, 0),
                )
                await cursor.close()
                return result
        except Exception as exception:
            _translate_integrity_error(exception)
            raise


class CloudflareD1Adapter(DatabaseAdapter):
    def __init__(self, binding: Any):
        if binding is None:
            raise ValueError("Cloudflare D1 binding cannot be None")
        self.binding = binding

    @staticmethod
    def _to_python(value: Any) -> Any:
        converter = getattr(value, "to_py", None)
        return converter() if callable(converter) else value

    def _statement(self, query: str, params: Sequence[Any]) -> Any:
        statement = self.binding.prepare(query)
        if params:
            statement = statement.bind(*tuple(params))
        return statement

    async def fetch_all(
        self,
        query: str,
        params: Sequence[Any] = (),
    ) -> list[dict[str, Any]]:
        result = self._to_python(await self._statement(query, params).all())
        if isinstance(result, Mapping):
            rows = result.get("results", [])
        else:
            rows = result
        return [
            dict(self._to_python(row))
            for row in (rows or [])
        ]

    async def fetch_one(
        self,
        query: str,
        params: Sequence[Any] = (),
    ) -> dict[str, Any] | None:
        rows = await self.fetch_all(query, params)
        return rows[0] if rows else None

    async def execute(
        self,
        query: str,
        params: Sequence[Any] = (),
    ) -> ExecuteResult:
        try:
            result = self._to_python(await self._statement(query, params).run())
        except Exception as exception:
            _translate_integrity_error(exception)
            raise
        metadata = result.get("meta", result) if isinstance(result, Mapping) else {}
        last_row_id = metadata.get("last_row_id", metadata.get("lastRowId"))
        rows_affected = metadata.get(
            "changes",
            metadata.get("rows_written", 0),
        )
        return ExecuteResult(
            last_row_id=int(last_row_id) if last_row_id is not None else None,
            rows_affected=int(rows_affected or 0),
        )


def _require_text(item: dict[str, Any], field: str, table: str, index: int) -> str:
    value = item.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{table}[{index}].{field} 必须是非空字符串")
    return value.strip()


def _validate_unique(
    items: list[dict[str, Any]],
    fields: tuple[str, ...],
    table: str,
) -> None:
    seen: set[tuple[str, ...]] = set()
    for index, item in enumerate(items):
        key = tuple(_require_text(item, field, table, index) for field in fields)
        if key in seen:
            raise ValueError(f"{table} 中存在重复种子：{' / '.join(key)}")
        seen.add(key)


def validate_seed_data(payload: Any) -> dict[str, list[dict[str, Any]]]:
    if not isinstance(payload, dict):
        raise ValueError("seed_data.json 顶层必须是 JSON 对象")

    table_names = ("seasonal_ingredients", "recipes", "takeout_places")
    normalized: dict[str, list[dict[str, Any]]] = {}
    for table_name in table_names:
        items = payload.get(table_name)
        if not isinstance(items, list):
            raise ValueError(f"seed_data.json 缺少数组字段：{table_name}")
        if not all(isinstance(item, dict) for item in items):
            raise ValueError(f"{table_name} 中的每一项都必须是 JSON 对象")
        normalized[table_name] = items

    ingredients = normalized["seasonal_ingredients"]
    _validate_unique(ingredients, ("name",), "seasonal_ingredients")
    for index, item in enumerate(ingredients):
        _require_text(item, "name", "seasonal_ingredients", index)
        category = _require_text(item, "category", "seasonal_ingredients", index)
        if category not in SEASONAL_CATEGORIES:
            raise ValueError(f"seasonal_ingredients[{index}].category 不支持：{category}")

        months = item.get("months")
        if (
            not isinstance(months, list)
            or not months
            or any(not isinstance(month, int) or month < 1 or month > 12 for month in months)
        ):
            raise ValueError(f"seasonal_ingredients[{index}].months 必须是 1-12 的月份数组")
        if len(months) != len(set(months)):
            raise ValueError(f"seasonal_ingredients[{index}].months 不能包含重复月份")

        if not isinstance(item.get("region", "通用"), str):
            raise ValueError(f"seasonal_ingredients[{index}].region 必须是字符串")
        if not isinstance(item.get("tip", ""), str):
            raise ValueError(f"seasonal_ingredients[{index}].tip 必须是字符串")

    recipes = normalized["recipes"]
    _validate_unique(recipes, ("title",), "recipes")
    for index, item in enumerate(recipes):
        _require_text(item, "title", "recipes", index)
        meal_type = _require_text(item, "meal_type", "recipes", index)
        if meal_type not in MEAL_TYPES:
            raise ValueError(f"recipes[{index}].meal_type 不支持：{meal_type}")

        cook_minutes = item.get("cook_minutes")
        if not isinstance(cook_minutes, int) or cook_minutes <= 0:
            raise ValueError(f"recipes[{index}].cook_minutes 必须是正整数")
        servings = item.get("servings", 2)
        if not isinstance(servings, int) or servings <= 0:
            raise ValueError(f"recipes[{index}].servings 必须是正整数")

        ingredients_value = item.get("ingredients")
        if not isinstance(ingredients_value, list) or not ingredients_value:
            raise ValueError(f"recipes[{index}].ingredients 必须是非空数组")
        for ingredient_index, ingredient in enumerate(ingredients_value):
            if not isinstance(ingredient, dict):
                raise ValueError(
                    f"recipes[{index}].ingredients[{ingredient_index}] 必须是 JSON 对象"
                )
            _require_text(
                ingredient,
                "name",
                f"recipes[{index}].ingredients",
                ingredient_index,
            )
            _require_text(
                ingredient,
                "amount",
                f"recipes[{index}].ingredients",
                ingredient_index,
            )

        steps = item.get("steps")
        if (
            not isinstance(steps, list)
            or not steps
            or any(not isinstance(step, str) or not step.strip() for step in steps)
        ):
            raise ValueError(f"recipes[{index}].steps 必须是非空字符串数组")
        if not isinstance(item.get("season_tags", ""), str):
            raise ValueError(f"recipes[{index}].season_tags 必须是字符串")

    takeout_places = normalized["takeout_places"]
    _validate_unique(takeout_places, ("shop_name", "signature_dish"), "takeout_places")
    for index, item in enumerate(takeout_places):
        _require_text(item, "shop_name", "takeout_places", index)
        _require_text(item, "signature_dish", "takeout_places", index)
        price_level = _require_text(item, "price_level", "takeout_places", index)
        vibe_tag = _require_text(item, "vibe_tag", "takeout_places", index)
        if price_level not in PRICE_LEVELS:
            raise ValueError(f"takeout_places[{index}].price_level 不支持：{price_level}")
        if vibe_tag not in VIBE_TAGS:
            raise ValueError(f"takeout_places[{index}].vibe_tag 不支持：{vibe_tag}")

        is_avoid = item.get("is_avoid", 0)
        if is_avoid not in (0, 1, False, True):
            raise ValueError(f"takeout_places[{index}].is_avoid 只能是 0 或 1")
        if not isinstance(item.get("note", ""), str):
            raise ValueError(f"takeout_places[{index}].note 必须是字符串")

        days_ago = item.get("last_ordered_days_ago")
        if days_ago is not None and (not isinstance(days_ago, int) or days_ago < 0):
            raise ValueError(
                f"takeout_places[{index}].last_ordered_days_ago 必须是非负整数或 null"
            )
        last_ordered_at = item.get("last_ordered_at")
        if days_ago is None and last_ordered_at is not None:
            if not isinstance(last_ordered_at, str):
                raise ValueError(
                    f"takeout_places[{index}].last_ordered_at 必须是 YYYY-MM-DD 字符串"
                )
            try:
                date.fromisoformat(last_ordered_at)
            except ValueError as exc:
                raise ValueError(
                    f"takeout_places[{index}].last_ordered_at 必须是 YYYY-MM-DD"
                ) from exc

    return normalized


def load_seed_data(json_path: Path = SEED_DATA_PATH) -> dict[str, list[dict[str, Any]]]:
    if not json_path.exists():
        raise FileNotFoundError(f"Seed data file not found: {json_path}")
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    return validate_seed_data(payload)


def load_schema_sql() -> str:
    return SCHEMA_PATH.read_text(encoding="utf-8")


def create_tables(conn: Any) -> None:
    conn.executescript(load_schema_sql())


def _build_seed_rows(
    payload: dict[str, list[dict[str, Any]]],
    today: date,
) -> tuple[list[tuple[Any, ...]], list[tuple[Any, ...]], list[tuple[Any, ...]]]:
    ingredients_rows = [
        (
            item["name"].strip(),
            item["category"].strip(),
            json.dumps(item["months"], ensure_ascii=False),
            item.get("region", "通用"),
            item.get("tip", ""),
        )
        for item in payload["seasonal_ingredients"]
    ]

    recipes_rows = [
        (
            item["title"].strip(),
            item["meal_type"].strip(),
            item["cook_minutes"],
            item.get("servings", 2),
            json.dumps(item["ingredients"], ensure_ascii=False),
            json.dumps(item["steps"], ensure_ascii=False),
            item.get("season_tags", ""),
        )
        for item in payload["recipes"]
    ]

    takeout_rows = []
    for item in payload["takeout_places"]:
        days_ago = item.get("last_ordered_days_ago")
        last_ordered_at = (
            (today - timedelta(days=days_ago)).isoformat()
            if days_ago is not None
            else item.get("last_ordered_at")
        )
        takeout_rows.append(
            (
                item["shop_name"].strip(),
                item["signature_dish"].strip(),
                item["price_level"].strip(),
                item["vibe_tag"].strip(),
                item.get("note", ""),
                int(item.get("is_avoid", 0)),
                last_ordered_at,
            )
        )

    return ingredients_rows, recipes_rows, takeout_rows


def seed_database(
    conn: Any,
    payload: dict[str, list[dict[str, Any]]] | None = None,
    today: date | None = None,
) -> dict[str, int]:
    seed_payload = validate_seed_data(payload) if payload is not None else load_seed_data()
    rows_by_table = _build_seed_rows(seed_payload, today or date.today())

    seasonal_before = conn.total_changes
    conn.executemany(
        """
        INSERT OR IGNORE INTO seasonal_ingredients (name, category, months, region, tip)
        VALUES (?, ?, ?, ?, ?)
        """,
        rows_by_table[0],
    )
    seasonal_inserted = conn.total_changes - seasonal_before

    recipes_before = conn.total_changes
    conn.executemany(
        """
        INSERT OR IGNORE INTO recipes (
            title, meal_type, cook_minutes, servings,
            ingredients_json, steps_json, season_tags
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        rows_by_table[1],
    )
    recipes_inserted = conn.total_changes - recipes_before

    takeout_before = conn.total_changes
    conn.executemany(
        """
        INSERT OR IGNORE INTO takeout_places (
            shop_name, signature_dish, price_level, vibe_tag,
            note, is_avoid, last_ordered_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        rows_by_table[2],
    )
    takeout_inserted = conn.total_changes - takeout_before

    return {
        "seasonal_ingredients": seasonal_inserted,
        "recipes": recipes_inserted,
        "takeout_places": takeout_inserted,
    }


@contextmanager
def get_db_connection(db_path: Path | str = DB_PATH) -> Iterator[Any]:
    import sqlite3

    raw_path = os.fspath(db_path)
    if raw_path != ":memory:":
        Path(raw_path).parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(raw_path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def get_connection() -> Iterator[Any]:
    with get_db_connection(DB_PATH) as conn:
        yield conn


def _get_d1_binding(env: Any) -> Any:
    if env is None:
        return None

    binding = getattr(env, "DB", None)
    if binding is not None:
        return binding

    try:
        return env["DB"]
    except (KeyError, TypeError, AttributeError):
        return None


async def get_db(request: Request) -> DatabaseAdapter:
    env = request.scope.get("env")
    d1_binding = _get_d1_binding(env)
    if d1_binding is not None:
        return CloudflareD1Adapter(d1_binding)
    return LocalSQLiteAdapter(DB_PATH)


DatabaseDep = Annotated[DatabaseAdapter, Depends(get_db)]


def init_db() -> None:
    with get_connection() as conn:
        create_tables(conn)
        seed_database(conn)
