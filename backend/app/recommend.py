from __future__ import annotations

import itertools
import random
from datetime import datetime, timedelta, timezone

from .nutrition import RECIPES
from .catalog import AREAS
from .llm import explain_plate, template_reason

TZ = timezone(timedelta(hours=8))


def today_str() -> str:
    return datetime.now(TZ).date().isoformat()


def now_iso() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def split_keywords(text: str | None) -> list[str]:
    if not text:
        return []
    chunks = text.replace("，", ",").replace("、", ",").replace("；", ",").replace(" ", ",").split(",")
    return [item.strip() for item in chunks if item.strip()]


def supply_label(status: str) -> str:
    if status == "assumed_rice":
        return "菜单未单列，按窗口常备补充"
    return "食堂菜谱"


def price_ceiling(row) -> float:
    return row["price_max"] if row["price_max"] is not None else float("inf")


def floors_for_meal(conn, canteen: str, meal: str) -> list[str] | None:
    known = conn.execute("SELECT COUNT(*) AS n FROM hours WHERE canteen=?", (canteen,)).fetchone()["n"]
    floors = [row["floor"] for row in conn.execute("SELECT DISTINCT floor FROM dishes WHERE canteen=? ORDER BY floor", (canteen,))]
    if not known:
        return floors
    open_floors = [
        row["floor"]
        for row in conn.execute("SELECT floor FROM hours WHERE canteen=? AND meal=? ORDER BY floor", (canteen, meal))
    ]
    return open_floors


def dish_blocked(dish, allergens: list[str], avoids: list[str], disliked: set[str], excluded: set[str]) -> bool:
    if dish["id"] in disliked or dish["id"] in excluded:
        return True
    return matches_ingredient(dish, (*allergens, *avoids))


def matches_ingredient(dish, words) -> bool:
    name = dish["name"]
    ingredients = [row[0] for row in RECIPES.get(name, ())]
    return any(word and (word in name or any(word in ingredient for ingredient in ingredients))
               for word in words)


def allergen_warning(dish, allergens: list[str]) -> str:
    if not allergens:
        return ""
    if matches_ingredient(dish, allergens):
        return "菜名或参考配方含有已填写的过敏原，请避开"
    return "成分不明，请向窗口确认"


def combo_key(staple, protein, vegetable):
    return tuple(item["id"] if item is not None else None for item in (staple, protein, vegetable))


def breakfast_choices(conn, canteen, budget=None, allergens=(), avoids=(), disliked=(), excluded=()):
    staples = ("包子", "肉包", "菜包", "大包", "烧麦", "煎饼", "烧饼", "鸡蛋饼", "花卷", "馒头", "发糕", "油条", "豆沙包", "玉米贴饼")
    sides = ("茶叶蛋", "卤鸡蛋", "热卤鸡蛋", "煮鸡蛋", "水煮蛋", "白煮蛋", "荷包蛋")
    choices = []
    singles = []
    for floor in floors_for_meal(conn, canteen, "breakfast"):
        rows = conn.execute("SELECT * FROM dishes WHERE canteen=? AND floor=?", (canteen, floor))
        mains, porridges, extras = [], [], []
        for dish in rows:
            if dish_blocked(dish, allergens, avoids, disliked, excluded):
                continue
            name = dish["name"].strip()
            if name.endswith(staples):
                mains.append(dish)
            elif name.endswith("粥"):
                porridges.append(dish)
            elif name in sides or name.endswith(("豆浆", "纯牛奶", "豆腐脑")):
                extras.append(dish)
        for main in mains + porridges:
            price = price_ceiling(main)
            if budget is not None and price > budget:
                continue
            singles.append((main, None, None, price))
            companions = extras + porridges if main in mains else extras
            for side in companions:
                total = price + price_ceiling(side)
                if budget is None or total <= budget:
                    choices.append((main, side, None, total))
    return choices or singles


def iter_combos(dishes: list, budget: float | None, allergens, avoids, disliked, excluded):
    groups = {"主食": [], "蛋白质": [], "蔬菜": []}
    for dish in dishes:
        if dish["plate_role"] in groups and not dish_blocked(dish, allergens, avoids, disliked, excluded):
            groups[dish["plate_role"]].append(dish)
    if not all(groups.values()):
        return []
    found = []
    for staple, protein, vegetable in itertools.product(groups["主食"], groups["蛋白质"], groups["蔬菜"]):
        total = price_ceiling(staple) + price_ceiling(protein) + price_ceiling(vegetable)
        if budget is not None and total > budget:
            continue
        found.append((staple, protein, vegetable, total))
    return found


def can_plate(conn, canteen: str, meal: str) -> bool:
    if meal == "breakfast":
        return bool(breakfast_choices(conn, canteen))
    floors = floors_for_meal(conn, canteen, meal) or []
    for floor in floors:
        dishes = conn.execute("SELECT * FROM dishes WHERE canteen=? AND floor=?", (canteen, floor)).fetchall()
        if iter_combos(dishes, None, [], [], set(), set()):
            return True
    return False


def choose_floor(conn, canteen: str, meal: str, budget, allergens, avoids, disliked, excluded) -> str | None:
    floors = floors_for_meal(conn, canteen, meal) or []
    scored = []
    for floor in floors:
        dishes = conn.execute("SELECT * FROM dishes WHERE canteen=? AND floor=?", (canteen, floor)).fetchall()
        combos = iter_combos(dishes, budget, allergens, avoids, disliked, excluded)
        if not combos:
            continue
        confirmed = sum(1 for dish in dishes if dish["supply_status"] == "confirmed_demo")
        scored.append((confirmed >= 3, floor))
    if not scored:
        return None
    scored.sort(key=lambda item: (not item[0], item[1]))
    return scored[0][1]


def alternate_canteen(conn, current: str, meal: str) -> str | None:
    area = conn.execute("SELECT area FROM canteen_info WHERE name=?", (current,)).fetchone()
    area_name = area["area"] if area else ""
    names = [row["name"] for row in conn.execute("SELECT name FROM canteen_info WHERE name<>? ORDER BY name", (current,))]
    if area_name:
        same = []
        for name in names:
            info = conn.execute("SELECT area FROM canteen_info WHERE name=?", (name,)).fetchone()
            if info and info["area"] == area_name:
                same.append(name)
        plateable = [name for name in same if can_plate(conn, name, meal)]
        if current == "紫荆园" and "桃李园" in plateable:
            return "桃李园"
        if plateable:
            return plateable[0]
    for name in names:
        if can_plate(conn, name, meal):
            return name
    return None


def budget_for(profile, meal: str) -> float | None:
    if not profile:
        return None
    value = profile[f"budget_{meal}"] if meal in {"breakfast", "lunch", "dinner"} else None
    if value is None or value == "":
        return None
    return float(value)


def logged_items(conn, user_id: int, day: str, meal: str):
    log = conn.execute(
        "SELECT id FROM meal_logs WHERE user_id=? AND day=? AND meal=?",
        (user_id, day, meal),
    ).fetchone()
    if not log:
        return []
    return conn.execute(
        """
        SELECT meal_items.*, dishes.name, dishes.plate_role, dishes.protein_kind, dishes.canteen, dishes.kcal_min, dishes.kcal_max
        FROM meal_items LEFT JOIN dishes ON dishes.id = meal_items.dish_id
        WHERE meal_items.log_id=? ORDER BY meal_items.id
        """,
        (log["id"],),
    ).fetchall()


def shown_keys(conn, user_id: int, day: str, meal: str) -> set[tuple[str, str, str]]:
    rows = conn.execute(
        "SELECT staple_id, protein_id, vegetable_id FROM plans WHERE user_id=? AND day=? AND meal=?",
        (user_id, day, meal),
    ).fetchall()
    return {(row["staple_id"], row["protein_id"], row["vegetable_id"]) for row in rows if row["staple_id"]}


def pick_combo(combos, shown: set, regenerate: bool, first_lunch: tuple | None, dinner_mode: set | None):
    by_key = {combo_key(s, p, v): (s, p, v, total) for s, p, v, total in combos}
    if not regenerate and first_lunch and first_lunch in by_key and first_lunch not in shown:
        return by_key[first_lunch]
    pool = [item for key, item in by_key.items() if key not in shown]
    if not pool:
        return None
    if dinner_mode:
        varied = [combo for combo in pool if combo[1] and combo[1]["protein_kind"]
                  and combo[1]["protein_kind"] not in dinner_mode]
        pool = varied or pool
    return random.choice(pool)


def serialize_dish(dish, allergens: list[str]) -> dict:
    return {
        "id": dish["id"],
        "name": dish["name"],
        "canteen": dish["canteen"],
        "floor": dish["floor"],
        "role": dish["plate_role"],
        "protein_kind": dish["protein_kind"],
        "supply_status": dish["supply_status"],
        "supply_label": supply_label(dish["supply_status"]),
        "price_min": dish["price_min"],
        "price_max": dish["price_max"],
        "kcal_min": dish["kcal_min"],
        "kcal_max": dish["kcal_max"],
        "protein_g_min": dish["protein_g_min"],
        "protein_g_max": dish["protein_g_max"],
        "nutrition_source": dish["nutrition_source"],
        "nutrition_note": dish["nutrition_note"],
        "warning": allergen_warning(dish, allergens),
    }


def meal_canteen(profile, meal: str) -> str:
    if profile:
        if meal in ("breakfast", "lunch", "dinner") and profile[f"canteen_{meal}"]:
            return profile[f"canteen_{meal}"]
        if profile["preferred_canteen"]:
            return profile["preferred_canteen"]
    return "紫荆园"


def generate_plan(conn, user_id: int, day: str, meal: str, regenerate: bool, with_reason: bool = True, favorites_only: bool = False) -> dict:
    profile = conn.execute("SELECT * FROM profiles WHERE user_id=?", (user_id,)).fetchone()
    allergens = split_keywords(profile["allergens_text"] if profile else "")
    avoids = split_keywords(profile["avoid_text"] if profile else "")
    disliked = {row["dish_id"] for row in conn.execute("SELECT dish_id FROM dislikes WHERE user_id=?", (user_id,))}
    excluded = {
        row["dish_id"]
        for row in conn.execute(
            "SELECT dish_id FROM exclusions WHERE user_id=? AND day=? AND meal=?",
            (user_id, day, meal),
        )
    }
    canteen = meal_canteen(profile, meal)
    budget = budget_for(profile, meal)
    dishes = []
    floor = None
    favorites = {row["dish_id"] for row in conn.execute("SELECT dish_id FROM favorites WHERE user_id=?", (user_id,))} if favorites_only else set()
    if meal == "breakfast":
        combos = breakfast_choices(conn, canteen, budget, allergens, avoids, disliked, excluded)
    else:
        floors = floors_for_meal(conn, canteen, meal) if favorites_only else [
            choose_floor(conn, canteen, meal, budget, allergens, avoids, disliked, excluded)
        ]
        combos = []
        for floor in floors:
            if floor:
                dishes = conn.execute("SELECT * FROM dishes WHERE canteen=? AND floor=?", (canteen, floor)).fetchall()
                combos.extend(iter_combos(dishes, budget, allergens, avoids, disliked, excluded))
    if favorites_only:
        combos = [combo for combo in combos if any(dish and dish["id"] in favorites for dish in combo[:3])]
        if not combos:
            return {"ok": False, "meal": meal, "canteen": canteen, "items": [],
                    "message": "这家食堂暂无符合本餐预算和偏好的收藏搭配。可以在记餐时或在「我的食堂记录」里给喜欢的菜点心。"}
    shown = shown_keys(conn, user_id, day, meal)
    confirmed = [
        dish
        for dish in dishes
        if dish["supply_status"] == "confirmed_demo" and not dish_blocked(dish, allergens, avoids, disliked, excluded)
    ]
    first = None
    roles = {dish["plate_role"]: dish for dish in confirmed}
    if {"主食", "蛋白质", "蔬菜"} <= set(roles):
        first = (roles["主食"]["id"], roles["蛋白质"]["id"], roles["蔬菜"]["id"])
    dinner_mode = None
    earlier_meals = {"lunch": ("breakfast",), "dinner": ("breakfast", "lunch")}.get(meal, ())
    if earlier_meals:
        dinner_mode = {
            item["protein_kind"]
            for earlier in earlier_meals
            for item in logged_items(conn, user_id, day, earlier)
            if item["portion"] > 0 and item["protein_kind"]
        }
    chosen = None
    exhausted = False
    if combos:
        use_first = first if meal == "lunch" and not regenerate and not dinner_mode else None
        chosen = pick_combo(combos, shown, regenerate, use_first, dinner_mode)
        if chosen is None and shown:
            exhausted = True
            chosen = pick_combo(combos, set(), True, None, dinner_mode)
    if not chosen:
        alt = alternate_canteen(conn, canteen, meal)
        return {
            "ok": False,
            "canteen": canteen,
            "floor": floor,
            "meal": meal,
            "message": "当前食堂的菜单中没有符合预算和偏好的早餐，请查看窗口供应。" if meal == "breakfast" else "按当前预算和饮食偏好，这家食堂本餐开放的楼层里暂未找到同层的主食、蛋白质和蔬菜搭配。",
            "alternate_canteen": alt,
            "items": [],
        }
    staple, protein, vegetable, _total = chosen
    notes = ["这一层合规则的组合已经出完，已从头再抽。"] if exhausted else []
    if dinner_mode and protein:
        previous = conn.execute(
            "SELECT d.name FROM current_plans cp JOIN plans p ON p.id=cp.plan_id "
            "JOIN dishes d ON d.id=p.protein_id WHERE cp.user_id=? AND cp.day=? AND cp.meal=?",
            (user_id, day, meal),
        ).fetchone()
        if previous and previous["name"] != protein["name"]:
            notes.append(f"原安排为{previous['name']}，现调整为{protein['name']}。")
        kinds = "、".join(sorted(dinner_mode))
        rationale = "优先换一种蛋白质来源" if protein["protein_kind"] and protein["protein_kind"] not in dinner_mode else "按预算和偏好保留可选搭配"
        notes.append(f"依据今天已记录的餐食，已有{kinds}类食物，本餐{rationale}。")
    note = "".join(notes)
    items = [dish for dish in (staple, protein, vegetable) if dish is not None]
    floor = staple["floor"]
    forbidden = [row["name"] for row in dishes if row["name"] not in {item["name"] for item in items}]
    facts = {
        "goal": profile["goal"] if profile else "",
        "meal": meal,
        "items": [
            {
                "name": item["name"],
                "role": item["plate_role"],
                "supply": supply_label(item["supply_status"]),
                "kcal": [item["kcal_min"], item["kcal_max"]],
            }
            for item in items
        ],
        "forbidden_names": forbidden[:80],
    }
    reason = ""
    if with_reason:
        reason = explain_plate(facts) or template_reason(facts["items"], facts["goal"])
    cursor = conn.execute(
        "INSERT INTO plans(user_id, day, meal, canteen, floor, staple_id, protein_id, vegetable_id, note, reason, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            user_id,
            day,
            meal,
            canteen,
            floor,
            staple["id"],
            protein["id"] if protein else None,
            vegetable["id"] if vegetable else None,
            note,
            reason,
            now_iso(),
        ),
    )
    plan_id = cursor.lastrowid
    conn.execute(
        "INSERT INTO current_plans(user_id, day, meal, plan_id) VALUES (?, ?, ?, ?) ON CONFLICT(user_id, day, meal) DO UPDATE SET plan_id=excluded.plan_id",
        (user_id, day, meal, plan_id),
    )
    alt = alternate_canteen(conn, canteen, meal)
    return {
        "ok": True,
        "id": plan_id,
        "meal": meal,
        "canteen": canteen,
        "floor": floor,
        "reason": reason,
        "note": note,
        "alternate_canteen": alt,
        "items": [serialize_dish(item, allergens) for item in items],
        "exhausted": exhausted,
        "reason_pending": not reason,
    }


def fill_reason(conn, user_id: int, plan_id: int) -> str:
    plan = conn.execute("SELECT * FROM plans WHERE id=? AND user_id=?", (plan_id, user_id)).fetchone()
    if not plan:
        return ""
    profile = conn.execute("SELECT * FROM profiles WHERE user_id=?", (user_id,)).fetchone()
    items = []
    for key in ("staple_id", "protein_id", "vegetable_id"):
        if plan[key]:
            dish = conn.execute("SELECT * FROM dishes WHERE id=?", (plan[key],)).fetchone()
            if dish:
                items.append(dish)
    others = conn.execute(
        "SELECT name FROM dishes WHERE canteen=? AND floor=? LIMIT 80",
        (plan["canteen"], plan["floor"]),
    ).fetchall()
    allowed = {item["name"] for item in items}
    facts = {
        "goal": profile["goal"] if profile else "",
        "meal": plan["meal"],
        "items": [
            {
                "name": item["name"],
                "role": item["plate_role"],
                "supply": supply_label(item["supply_status"]),
                "kcal": [item["kcal_min"], item["kcal_max"]],
            }
            for item in items
        ],
        "forbidden_names": [row["name"] for row in others if row["name"] not in allowed],
    }
    reason = explain_plate(facts) or template_reason(facts["items"], facts["goal"])
    conn.execute("UPDATE plans SET reason=? WHERE id=?", (reason, plan_id))
    return reason
