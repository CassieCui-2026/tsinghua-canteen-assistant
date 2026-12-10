import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import Response
from app import db, main
from app.diet import text_estimate, valid_ranges
from app.order import SPICY, cuisine_basis, enhance_order, matches_form, parse_order


class MealFlow(unittest.TestCase):
    def test_ledger_and_planner(self):
        with tempfile.TemporaryDirectory() as tmp:
            seed = Path(__file__).resolve().parents[1] / "data/menu-seed.db"
            if not seed.exists():
                seed = seed.with_name("app.db")
            target = Path(tmp) / "app.db"
            shutil.copy(seed, target)
            with patch.object(db, "DB_PATH", target):
                main.startup()
                main.register({"display_name":"meal-flow-test", "password":"test-pass"}, Response())
                with db.session() as conn:
                    uid = conn.execute("SELECT max(id) FROM users").fetchone()[0]
                with patch.object(main, "user_from_request", return_value={"id":uid}):
                    main.update_profile({"goal":"增肌","training_days":"0,1,2,3,4,5,6",
                                         "preferred_canteen":"紫荆园","budget_lunch":30},None)
                    order = main.create_plan({"query":"午餐15元以内 想吃清淡点","meal":"dinner"},None)
                    self.assertTrue(order["ok"])
                    self.assertEqual(order["meal"],"lunch")
                    self.assertLessEqual(sum(d["price_max"] for d in order["items"]),15)
                    self.assertIn("只有主食和蔬菜",order["note"])
                    day = "2026-12-11"
                    meal = main.save_log({"day":day,"meal":"lunch","items":[
                        {"free_text":"无糖豆浆250ml","portion":0.5,"is_extra":True},
                        {"free_text":"鸡肉卷 [标签 310 16 9 41]","portion":0.5}]},None)
                    self.assertIn("训练",meal["dinner"]["note"])
                    self.assertIn("1 项文字补记",meal["dinner"]["note"])
                    log = main.get_logs(None,day)["meals"]["lunch"]["items"]
                    self.assertAlmostEqual(sum(i["portion"]*i["protein_g_min"] for i in log),11.75)
                    main.save_log({"day":"2026-12-04","meal":"lunch","items":[{"free_text":"青菜","portion":1}]},None)
                    weeks = main.review(None,day)
                    self.assertEqual([w["days"] for w in weeks],[1,1])
                    self.assertEqual(weeks[1]["veg"],1)

    def test_limits(self):
        self.assertEqual(parse_order("午餐不吃花生、虾和鸡蛋","lunch",[])[1]["avoid"],["花生","虾","鸡蛋"])
        self.assertIsNone(text_estimate("看不清食材")[0])
        self.assertFalse(valid_ranges([10,5]*4))
        self.assertEqual(text_estimate("外卖 [估算 200 300 10 15 5 7 20 40]")[0],[200,300,10,15,5,7,20,40])
        self.assertEqual(parse_order("想吃川菜，预算３０元", "lunch", [])[1]["cuisines"], ["川菜"])
        self.assertFalse(cuisine_basis({"name": "湘味蒸腊鸡", "category": "四川风味"}, "川菜"))

    def test_order_interpretation_and_follow_up(self):
        query = "晚饭二十五块以内，想吃鸡肉，别放辣，紫荆园二楼"
        meal, order = parse_order(query, "lunch", ["紫荆园"])
        self.assertEqual(meal, "dinner")
        self.assertEqual(order["budget"], 25)
        self.assertEqual(order["canteens"], ["紫荆园"])
        self.assertEqual(order["floors"], ["2F"])
        self.assertEqual(order["prefer_foods"], ["鸡肉"])
        self.assertEqual(order["avoid"], ["辣"])
        self.assertTrue(order["no_spicy"])
        _, refined = parse_order("再换一下，预算二十", meal, ["紫荆园"], order)
        self.assertEqual(refined["budget"], 20)
        self.assertEqual(refined["floors"], ["2F"])
        self.assertTrue(refined["no_spicy"])

        text = "练完腿想吃点顶饱的，预算25元，不吃牛肉"
        _, base = parse_order(text, "dinner", [])
        enriched = enhance_order(text, base, lambda _: {"hints": [
            {"type": "style", "value": "高蛋白", "quote": "练完腿"},
            {"type": "like", "value": "牛肉", "quote": "牛肉"},
            {"type": "avoid", "value": "鸡肉", "quote": "不吃鱼"},
        ]})
        self.assertIn("高蛋白", enriched["prefer_styles"])
        self.assertNotIn("牛肉", enriched["prefer_foods"])
        self.assertEqual(enriched["avoid"], ["牛肉"])
        self.assertEqual(enriched["budget"], 25)

    def test_cuisine_rerolls_keep_constraints_and_change_main(self):
        seed = Path(__file__).resolve().parents[1] / "data"
        source = seed / "menu-seed.db"
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "app.db"
            shutil.copy(source if source.exists() else seed / "app.db", target)
            with patch.object(db, "DB_PATH", target):
                main.startup()
                main.register({"display_name": "cuisine-test", "password": "test-pass"}, Response())
                with db.session() as conn:
                    uid = conn.execute("SELECT max(id) FROM users").fetchone()[0]
                    conn.execute(
                        "UPDATE profiles SET goal='增肌',training_days='0,1,2,3,4,5,6' WHERE user_id=?",
                        (uid,),
                    )
                with patch.object(main, "user_from_request", return_value={"id": uid}):
                    payload = {"meal": "lunch", "day": "2026-12-11"}
                    plan = main.create_plan({**payload, "query": "想吃川菜，预算30元"}, None)
                    mains = []
                    for i in range(7):
                        self.assertTrue(plan["ok"], plan)
                        self.assertIn("川菜", plan["note"])
                        self.assertIn("预算上限 30 元", plan["note"])
                        self.assertLessEqual(sum(d["price_max"] for d in plan["items"]), 30)
                        protein = next(d for d in plan["items"] if d["role"] == "蛋白质")
                        mains.append(protein["name"])
                        if i < 6:
                            plan = main.create_plan({**payload, "regenerate": True}, None)
                    self.assertEqual(len(set(mains)), 7, mains)
                    retry = main.exclude_dish({**payload, "dish_id": protein["id"], "reason": "dislike"}, None)
                    self.assertIn("川菜", retry["note"])
                    self.assertNotIn(protein["name"], {d["name"] for d in retry["items"]})
                    miss = main.create_plan({**payload, "query": "想吃川菜，预算1元"}, None)
                    self.assertFalse(miss["ok"])
                    self.assertIn("川菜", miss["message"])
                    plan = main.create_plan({
                        **payload, "query": "晚饭二十五块以内，想吃鸡肉，别放辣，紫荆园二楼"
                    }, None)
                    self.assertTrue(plan["ok"], plan)
                    self.assertEqual((plan["meal"], plan["canteen"], plan["floor"]), ("dinner", "紫荆园", "2F"))
                    self.assertLessEqual(sum(d["price_max"] for d in plan["items"]), 25)
                    self.assertFalse(any(word in d["name"] for word in SPICY for d in plan["items"]))
                    bowl = main.create_plan({**payload, "query": "午餐25元以内，要一份盖饭"}, None)
                    self.assertTrue(bowl["ok"], bowl)
                    self.assertEqual(len(bowl["items"]), 1)
                    with db.session() as conn:
                        dish = conn.execute("SELECT name, category FROM dishes WHERE id=?",
                                            (bowl["items"][0]["id"],)).fetchone()
                    self.assertTrue(matches_form(dish, "盖饭"), dict(dish))
