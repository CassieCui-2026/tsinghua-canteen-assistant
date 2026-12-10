import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import Response
from app import db, main
from app.diet import parse_order, text_estimate, valid_ranges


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
