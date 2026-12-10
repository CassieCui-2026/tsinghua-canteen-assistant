from __future__ import annotations

# 每 100 克。来源标记为 compiled：整理自《中国食物成分表》第 6 版常见食材的能量和一般营养成分。
INGREDIENTS = {
    "米饭": (116, 2.6, 0.3, 25.9),
    "鸡": (145, 20.3, 6.7, 0.9),
    "花生": (574, 21.9, 48.0, 21.7),
    "植物油": (899, 0.0, 99.9, 0.0),
    "西兰花": (33, 4.1, 0.6, 4.3),
    "蛋": (144, 13.3, 8.8, 2.8),
    "洋葱": (40, 1.1, 0.2, 9.0),
    "北豆腐": (98, 12.2, 4.8, 1.5),
    "豆浆": (31, 3.0, 1.6, 1.2),
}

# 菜名 -> [(食材, 克数, 是否油)]
RECIPES = {
    "米饭": [("米饭", 200, False)],
    "宫保鸡丁": [("鸡", 100, False), ("花生", 10, False), ("植物油", 10, True)],
    "蒜蓉西兰花": [("西兰花", 150, False), ("植物油", 5, True)],
    "洋葱鸡蛋": [("蛋", 50, False), ("洋葱", 80, False), ("植物油", 8, True)],
    "三鲜白玉豆腐": [("北豆腐", 150, False)],
    "豆浆": [("豆浆", 250, False)],
}

ROUGH = {
    "主食": (160, 280, 3, 8, 0.5, 4, 30, 60),
    "蛋白质": (140, 320, 12, 28, 6, 20, 2, 15),
    "蔬菜": (30, 120, 1, 5, 0.5, 8, 3, 12),
    "套餐": (450, 800, 15, 35, 12, 30, 45, 90),
    "饮品": (20, 180, 0, 6, 0, 6, 2, 30),
    "其他": (80, 400, 2, 20, 2, 20, 5, 40),
}


def _add(base: list[float], ingredient: str, grams: float) -> None:
    kcal, protein, fat, cho = INGREDIENTS[ingredient]
    scale = grams / 100
    base[0] += kcal * scale
    base[1] += protein * scale
    base[2] += fat * scale
    base[3] += cho * scale


def recipe_range(name: str) -> tuple[float, float, float, float, float, float, float, float, str] | None:
    recipe = RECIPES.get(name)
    if not recipe:
        return None
    low = [0.0, 0.0, 0.0, 0.0]
    high = [0.0, 0.0, 0.0, 0.0]
    for ingredient, grams, is_oil in recipe:
        _add(high, ingredient, grams)
        if not is_oil:
            _add(low, ingredient, grams)
    note = "按食物成分表食材数据和演示用熟重估算，油量取 0 到常见用量。不是食堂公布值。"
    return (low[0], high[0], low[1], high[1], low[2], high[2], low[3], high[3], note)


def rough_range(plate_role: str | None) -> tuple[float, float, float, float, float, float, float, float, str]:
    values = ROUGH.get(plate_role or "", ROUGH["其他"])
    return (*values, "按角色粗估，不是这道菜的实测值。")


def apply_nutrition() -> None:
    from .db import session

    with session() as conn:
        rows = conn.execute("SELECT id, name, plate_role FROM dishes").fetchall()
        for row in rows:
            recipe = recipe_range(row["name"])
            if recipe:
                kcal_min, kcal_max, pmin, pmax, fmin, fmax, cmin, cmax, note = recipe
                source = "compiled"
            else:
                kcal_min, kcal_max, pmin, pmax, fmin, fmax, cmin, cmax, note = rough_range(row["plate_role"])
                source = "rough"
            conn.execute(
                """
                UPDATE dishes SET
                  kcal_min=?, kcal_max=?, protein_g_min=?, protein_g_max=?,
                  fat_g_min=?, fat_g_max=?, cho_g_min=?, cho_g_max=?,
                  nutrition_source=?, nutrition_note=COALESCE(nutrition_note, ?)
                WHERE id=?
                """,
                (kcal_min, kcal_max, pmin, pmax, fmin, fmax, cmin, cmax, source, note, row["id"]),
            )
