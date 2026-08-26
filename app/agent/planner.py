"""指令驱动规划器：LLM 解析用户指令 + 字段画像 → 结构化分析计划

三重防线（对应 UPGRADE_PLAN 的风险设计）：
1. JSON 提取：剥离 Markdown 代码块，宽松解析
2. Schema 校验：analysis_steps 白名单、focus_columns 必须是数据真实列
3. 降级：未配置 LLM / 解析失败 → 返回默认全流程计划

确定性分析仍全程序化，LLM 只决定「分析什么、怎么做、做不做建模」。
"""
from __future__ import annotations

import json
import re

from app.core.config import LLM_ENABLED

# 合法分析步骤
VALID_STEPS = {"distribution", "correlation", "trend", "category"}


def build_plan_prompt(instruction: str, summary: dict) -> str:
    cols = summary.get("column_names") or []
    types = summary.get("column_types") or {}
    lines = "\n".join(f"- {c}（{types.get(c, '?')}）" for c in cols[:30])
    return f"""你是数据分析规划师。根据用户的【分析指令】和【数据字段画像】，
输出一个 JSON 格式的分析计划，不要输出任何其他内容。

【分析指令】
{instruction or "（未提供，按默认全流程分析）"}

【数据字段画像】
{lines}

【JSON 格式】
{{
  "goal": "一句话描述本次分析目标",
  "focus_columns": ["用户最关心的数值列名"],
  "analysis_steps": ["distribution", "correlation", "trend", "category"],
  "modeling": true,
  "insight": true
}}

【约束】
- focus_columns 只能从字段画像中真实存在的数值列里选，最多 4 个
- analysis_steps 只能从 distribution/correlation/trend/category 中选择
- modeling 表示是否做趋势回归+预测，insight 表示是否对结果做业务解读
- 严格输出单个 JSON 对象"""


def extract_json(text: str) -> dict | None:
    """从模型输出中提取 JSON（容忍 markdown 代码块与前后杂质）"""
    if not text:
        return None
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if m:
        text = m.group(1).strip()
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        # 尝试截取第一个 { 到最后一个 }
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return None
        try:
            obj = json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            return None
    return obj if isinstance(obj, dict) else None


def validate_plan(plan: dict, summary: dict) -> dict:
    """校验并归一化计划；非法字段回退默认值"""
    numeric = set(summary.get("numeric_columns") or [])
    valid_cols = [c for c in (plan.get("focus_columns") or []) if c in numeric][:4]
    steps = [s for s in (plan.get("analysis_steps") or []) if s in VALID_STEPS]
    # 去重保序
    steps = list(dict.fromkeys(steps))
    return {
        "goal": str(plan.get("goal") or "").strip()[:100],
        "focus_columns": valid_cols,
        "analysis_steps": steps,
        "modeling": bool(plan.get("modeling", True)),
        "insight": bool(plan.get("insight", True)),
    }


def default_plan(instruction: str, summary: dict) -> dict:
    """默认全流程计划（LLM 不可用或解析失败时）"""
    numeric = summary.get("numeric_columns") or []
    return {
        "goal": instruction or "全流程数据分析",
        "focus_columns": numeric[:4],
        "analysis_steps": ["distribution", "correlation", "trend", "category"],
        "modeling": True,
        "insight": True,
    }


def plan_from_llm(instruction: str, summary: dict) -> dict:
    """调用 LLM 生成计划（未配置 Key / 调用失败时返回默认计划）"""
    if not LLM_ENABLED:
        return default_plan(instruction, summary)
    try:
        from langchain_openai import ChatOpenAI
        from app.core.config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL
        llm = ChatOpenAI(model=LLM_MODEL, api_key=LLM_API_KEY,
                         base_url=LLM_BASE_URL or None, temperature=0)
        reply = llm.invoke(build_plan_prompt(instruction, summary)).content
        obj = extract_json(reply)
        if obj is None:
            return default_plan(instruction, summary)
        plan = validate_plan(obj, summary)
        # 若 LLM 一个有效步骤都没给出，说明理解失败，降级默认
        if not plan["analysis_steps"]:
            return default_plan(instruction, summary)
        return plan
    except Exception:  # noqa: BLE001
        return default_plan(instruction, summary)
