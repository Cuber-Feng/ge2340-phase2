import json
import re
from pathlib import Path

import ollama


MODEL = "qwen3:0.6b"
MAIL_JSON_DIR = Path(__file__).resolve().parent.parent / "mail_json"
MONTH_PATTERN = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|"
    r"Dec(?:ember)?)"
)
DATE_PATTERN = re.compile(
    rf"(?<!\d)(?:"
    rf"\d{{4}}[-/.]\d{{1,2}}[-/.]\d{{1,2}}"
    rf"|\d{{4}}年\d{{1,2}}月\d{{1,2}}日?"
    rf"|\d{{1,2}}[./-]\d{{1,2}}(?:[./-]\d{{2,4}})?"
    rf"|{MONTH_PATTERN}\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,\s*\d{{4}})?"
    rf"|\d{{1,2}}(?:st|nd|rd|th)?\s+{MONTH_PATTERN}(?:\s+\d{{4}})?"
    rf")(?:[ T]\d{{1,2}}:\d{{2}}(?:\s*[AP]M)?)?(?!\d)",
    re.IGNORECASE,
)
CATEGORIES = (
    "公告",
    "推广",
    "账户/安全通知",
    "应用/产品通知",
    "会议/活动",
    "技术支持",
    "其他",
)


def _known_category(email_text: str) -> str | None:
    normalized_text = email_text.casefold()
    if any(
        marker in normalized_text
        for marker in (
            "announcement portal",
            "posting digest",
            "university announcement",
            "bulletin",
            "公告",
            "通告",
        )
    ):
        return "公告"
    if any(
        marker in normalized_text
        for marker in (
            "promotion",
            "discount",
            "black friday",
            "coupon",
            "special offer",
            "推广",
            "促销",
            "優惠",
            "优惠",
            "折扣",
        )
    ):
        return "推广"
    return None


def _date_contexts(email_text: str) -> tuple[list[str], str]:
    text_without_urls = re.sub(r"https?://\S+", "[链接]", email_text)
    matches = list(DATE_PATTERN.finditer(text_without_urls))
    date_candidates = list(dict.fromkeys(match.group(0) for match in matches))

    contexts = []
    occurrences: dict[str, int] = {}
    for match in matches:
        date = match.group(0)
        occurrences[date] = occurrences.get(date, 0) + 1
        if occurrences[date] > 2:
            continue

        start = max(0, match.start() - 160)
        end = min(len(text_without_urls), match.end() + 160)
        contexts.append(f"{date}：{text_without_urls[start:end].strip()}")
        if len(contexts) == 8:
            break

    return date_candidates, "\n".join(contexts)


def _output_schema(date_candidates: list[str]) -> dict:
    date_schema = {"type": "string"}
    if date_candidates:
        date_schema["enum"] = date_candidates

    task_item = {
        "type": "object",
        "properties": {
            "date": date_schema,
            "description": {"type": "string", "maxLength": 60},
        },
        "required": ["date", "description"],
        "additionalProperties": False,
    }
    task_list = {"type": "array", "items": task_item, "maxItems": 6}
    if not date_candidates:
        task_list["maxItems"] = 0

    return {
        "type": "object",
        "properties": {
            "category": {"type": "string", "enum": list(CATEGORIES)},
            "tasks": task_list,
        },
        "required": ["category", "tasks"],
        "additionalProperties": False,
    }


def process_email(email_text: str) -> str:
    """判断邮件类型，并提取邮件中明确注明日期或时间的任务和事件。"""
    if not isinstance(email_text, str):
        raise TypeError("email_text 必须是 str")
    if not email_text.strip():
        raise ValueError("邮件内容不能为空")

    date_candidates, date_contexts = _date_contexts(email_text)
    category_input = email_text[:2500]
    response = ollama.chat(
        model=MODEL,
        think=False,
        messages=[
            {
                "role": "system",
                "content": (
                    "分析邮件，只输出 JSON，不要添加解释或建议。\n"
                    "category 只选一个最符合的类别：公告、推广、账户/安全通知、"
                    "应用/产品通知、会议/活动、技术支持、其他。公告包括学校或机构"
                    "发布、公告栏和公告摘要；推广包括广告、优惠、折扣和促销。\n"
                    "tasks 只列日期片段中明确关联的活动、截止日期或待办。description"
                    "只写那天发生什么或要做什么，最多约30个中文字；不要抄整段内容、"
                    "广告条款或通用建议。不要把邮件收发/发布时间或旧邮件引用日期"
                    "当成活动日期，不要猜日期。\n"
                    f"可用的原文日期仅有：{date_candidates or '无'}。"
                    "date 必须原样选用其中一个。没有日期对应的明确事项时，"
                    "tasks 必须为空数组。"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"邮件原文开头（用于判断类型）：\n{category_input}\n\n"
                    f"日期附近的原文片段（用于提取任务）：\n{date_contexts or '无日期'}"
                ),
            },
        ],
        format=_output_schema(date_candidates),
    )

    try:
        result = json.loads(response.message.content)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Ollama 未返回有效的 JSON 分析结果") from exc

    category = _known_category(email_text) or result.get("category")
    tasks = result.get("tasks")
    if category not in CATEGORIES or not isinstance(tasks, list):
        raise RuntimeError("Ollama 返回的分析结果缺少有效的邮件类型或任务列表")

    task_lines = []
    for task in tasks:
        if not isinstance(task, dict):
            raise RuntimeError("Ollama 返回了格式错误的任务")
        date = task.get("date", "").strip()
        description = task.get("description", "").strip()
        if not date or not description:
            raise RuntimeError("Ollama 返回的任务缺少日期或事项说明")
        task_lines.append(f"{date}：{description}")

    return f"邮件内容：{category}\n任务：\n" + "\n".join(task_lines)

if __name__ == "__main__":
    for email_file in MAIL_JSON_DIR.glob("*.json"):
        with email_file.open("r", encoding="utf-8") as email_file_stream:
            email_data = json.load(email_file_stream)

        email_text = (
            f"{email_data.get('subject', '')}\n{email_data.get('body', '')}".strip()
        )
        analysis_result = process_email(email_text)
        print(
            f"邮件文件: {email_file.name}\n"
            f"分析结果:\n{analysis_result}\n{'-' * 40}"
        )