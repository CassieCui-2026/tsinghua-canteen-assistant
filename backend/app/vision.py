"""Photo recognition against the selected canteen's local catalog."""
import base64
import json
import os
from urllib import request

from .llm import _extract_json
from .diet import valid_ranges


def recognize(image, mime, dishes):
    key = os.getenv("DASHSCOPE_API_KEY")
    if not key:
        raise ValueError("请在应用目录的 .env 中设置 DASHSCOPE_API_KEY，重新启动后再识别。")
    prompt = (
        "请逐区域清点照片中实际可见的食物，可来自外卖、家常菜或任何餐厅。"
        "先找出所有装有食物的容器和餐盒分格，再逐一观察；检查边缘、小碗、主食、配菜和饮品有无遗漏。"
        "只列可见食物，不按营养类别凑数。混合菜作为一道菜，不把配料拆成几道。"
        "不能判断具体做法或品种时用朴素可见名称；不要推测隐藏食材或餐厅。"
        '只返回 JSON {"items":[{"name":"食物名称","portion":1}]}；没有食物返回空列表。'
        "portion 是可见份量的粗估，可取 0.25、0.5、1。"
    )
    photo = "data:" + mime + ";base64," + base64.b64encode(image).decode("ascii")
    entries = model_json([{"type": "text", "text": prompt},
                          {"type": "image_url", "image_url": {"url": photo}}], key)["items"]
    if not isinstance(entries, list):
        raise TypeError("invalid items")
    catalog = {}
    for row in dishes:
        catalog.setdefault(row["name"], row)
    aliases = {"白米饭": "米饭", "番茄炒蛋": "西红柿鸡蛋", "西红柿炒鸡蛋": "西红柿鸡蛋",
               "番茄炒鸡蛋": "西红柿鸡蛋"}
    result = []
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            continue
        name = entry["name"].strip()[:80]
        if not name:
            continue
        portion = entry.get("portion")
        item = {"name": name, "portion": portion if type(portion) in (int, float) and portion in (0.25, 0.5, 1) else 1}
        row = catalog.get(name) or catalog.get(aliases.get(name))
        if row is None:
            item["free_text"] = name
        else:
            item.update(dish_id=row["id"], role=row["plate_role"], name=row["name"])
        result.append(item)
    return result


def model_json(content, key, timeout=45):
    payload = {"model": os.getenv("VISION_MODEL", "qwen3-vl-plus"),
               "messages": [{"role": "user", "content": content}]}
    base = os.getenv("VISION_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
    req = request.Request(base.rstrip("/") + "/chat/completions", data=json.dumps(payload).encode(),
                          headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    with request.urlopen(req, timeout=timeout) as response:
        answer = json.load(response)["choices"][0]["message"]["content"]
    return _extract_json(answer)


def estimate_description(description, key):
    prompt = ("估算下述食物按描述的数量食用时的营养区间。没有数量时假设普通一人份。"
              "考虑外卖做法、用油与糖量差异。只返回JSON对象，values数组按顺序为热量千卡、"
              "蛋白质克、脂肪克、碳水克各自的下限和上限，共8个数字。如果无法估算则返回空数组。"
              "以下是食物描述数据：" + json.dumps(description, ensure_ascii=False))
    values = model_json(prompt, key).get("values")
    return [round(v, 1) for v in values] if valid_ranges(values) else None
