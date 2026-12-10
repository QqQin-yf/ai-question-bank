import json
import re
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def request_candidate(url, model, api_key, knowledge_point, difficulty):
    instruction = (
        "为课程题库编写一道中文单选题，有四个不同的选项和一个明确的正确答案。"
        '只返回 JSON 对象，字段为 stem（题干）、options（四个字符串）、'
        'correct_position（正确选项的整数下标，从 0 开始）、explanation（简短解析）。'
    )
    content = request_text(url, model, api_key, instruction, {"知识点": knowledge_point, "难度": difficulty})
    fence = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", content, re.DOTALL | re.IGNORECASE)
    return json.loads(fence.group(1) if fence else content)


def request_text(url, model, api_key, instruction, context):
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": instruction},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ],
    }
    if urlsplit(url).hostname == "api.deepseek.com":
        payload["thinking"] = {"type": "disabled"}
    request = Request(url, json.dumps(payload).encode("utf-8"), {"Content-Type": "application/json"}, method="POST")
    if api_key:
        request.add_unredirected_header("Authorization", f"Bearer {api_key}")
    with urlopen(request, timeout=20) as response:
        result = json.loads(response.read(64 * 1024))
    return result["choices"][0]["message"]["content"].strip()
