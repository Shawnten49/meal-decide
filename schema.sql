CREATE TABLE IF NOT EXISTS seasonal_ingredients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    months TEXT NOT NULL,
    region TEXT NOT NULL DEFAULT '通用',
    tip TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS recipes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    meal_type TEXT NOT NULL,
    cook_minutes INTEGER NOT NULL,
    servings INTEGER NOT NULL DEFAULT 2,
    ingredients_json TEXT NOT NULL,
    steps_json TEXT NOT NULL,
    season_tags TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS takeout_places (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_name TEXT NOT NULL,
    signature_dish TEXT NOT NULL,
    price_level TEXT NOT NULL,
    vibe_tag TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    is_avoid INTEGER NOT NULL DEFAULT 0 CHECK (is_avoid IN (0, 1)),
    last_ordered_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_seasonal_ingredients_category
    ON seasonal_ingredients(category);
CREATE INDEX IF NOT EXISTS idx_recipes_cook_minutes
    ON recipes(cook_minutes);
CREATE INDEX IF NOT EXISTS idx_takeout_places_is_avoid
    ON takeout_places(is_avoid);

CREATE UNIQUE INDEX IF NOT EXISTS uq_seasonal_ingredients_name
    ON seasonal_ingredients(name);
CREATE UNIQUE INDEX IF NOT EXISTS uq_recipes_title
    ON recipes(title);
CREATE UNIQUE INDEX IF NOT EXISTS uq_takeout_places_shop_signature
    ON takeout_places(shop_name, signature_dish);
