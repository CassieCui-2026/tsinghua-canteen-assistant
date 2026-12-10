from __future__ import annotations

import json
import re
import tempfile
import urllib.error
import urllib.request

from .config import (
    CURSOR_API_KEY,
    CURSOR_MODEL,
    DEEPSEEK_API_KEY,
    DEEPSEEK_BASE_URL,
    DEEPSEEK_MODEL,
    LLM_PROVIDER,
)

ROLES = {"主食", "蛋白质", "蔬菜", "套餐", "饮品", "其他"}
KINDS = {"", "蛋", "豆制品", "鸡", "鱼", "其他荤"}


class LlmError(Exception):
    pass


def _extract_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text).strip()
        text = re.sub(r"```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.S)
        if not match:
            raise LlmError("没有找到 JSON")
        return json.loads(match.group(0))


def _deepseek(system: str, user: str, timeout: int) -> str:
    if not DEEPSEEK_API_KEY:
        raise LlmError("没有 DeepSeek 密钥")
    payload = {
        "model": DEEPSEEK_MODEL or "deepseek-chat",
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }
    request = urllib.request.Request(
        f"{DEEPSEEK_BASE_URL}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise LlmError(f"DeepSeek HTTP {exc.code}: {detail}") from exc
    except Exception as exc:
        raise LlmError(str(exc)) from exc
    return body["choices"][0]["message"]["content"]


def _cursor(system: str, user: str, timeout: int) -> str:
    if not CURSOR_API_KEY:
        raise LlmError("没有 Cursor 密钥")
    try:
        from cursor_sdk import Agent
    except ImportError as exc:
        raise LlmError("未安装 cursor SDK，不能调用 Cursor API") from exc
    prompt = f"{system}\n\n{user}\n\n只返回一个 JSON 对象，不要改任何文件。"
    with tempfile.TemporaryDirectory(prefix="canteen-plan-") as directory:
        try:
            result = Agent.prompt(
                prompt,
                api_key=CURSOR_API_KEY,
                model=CURSOR_MODEL or "composer-2.5",
                local={"cwd": directory},
            )
        except TypeError:
            result = Agent.prompt(prompt, api_key=CURSOR_API_KEY, model={"id": CURSOR_MODEL or "composer-2.5"})
    text = getattr(result, "result", None) or getattr(result, "text", None) or str(result)
    if not text:
        raise LlmError("Cursor 没有返回文本")
    return text


def complete_json(system: str, user: str, timeout: int = 45) -> dict:
    provider = LLM_PROVIDER
    if provider == "cursor":
        raw = _cursor(system, user, timeout)
    elif provider == "deepseek":
        raw = _deepseek(system, user, timeout)
    else:
        raise LlmError(f"未知 LLM_PROVIDER: {provider}")
    return _extract_json(raw)


def explain_plate(facts: dict) -> str | None:
    allowed = [item["name"] for item in facts.get("items", [])]
    system = (
        "你是清华食堂饮食助手。只根据给定事实写两句搭配理由。"
        "不要新增菜名，不要建议跳过下一餐，不要给这餐打分。"
        "返回 JSON：{\"reason\": \"...\"}。"
    )
    user = json.dumps({key: value for key, value in facts.items() if key != "forbidden_names"}, ensure_ascii=False)
    try:
        data = complete_json(system, user, timeout=45)
    except Exception:
        return None
    reason = str(data.get("reason", "")).strip()
    if not reason:
        return None
    for name in facts.get("forbidden_names") or []:
        if name and name not in allowed and name in reason:
            return None
    return reason


def template_reason(items: list[dict], goal: str) -> str:
    names = "、".join(item["name"] for item in items)
    goal_text = {
        "增肌": "蛋白质来自鱼、鸡或豆制品会更合适",
        "减脂": "蔬菜可以多一点，少选油炸和浓酱",
        "维持": "主食、蛋白质和蔬菜各一份就比较均衡",
        "均衡": "主食、蛋白质和蔬菜各一份就比较均衡",
    }.get(goal or "", "主食、蛋白质和蔬菜各一份就比较均衡")
    return f"这一餐可以是{names}。{goal_text}。油和实际份量会影响热量，所以只给一个大概范围。"
