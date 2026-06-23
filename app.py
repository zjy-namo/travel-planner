import os
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from flask import Flask, request, jsonify, Response
import requests
from dotenv import load_dotenv

load_dotenv()

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"
MODEL_NAME = "deepseek-chat"

app = Flask(__name__, static_folder="static", static_url_path="")


def _clean_headers(resp):
    # 清除任何潜在的 Content-Disposition（wsgiref 不会自动写 Date，但 Flask Response 会写一次）
    try:
        if "Content-Disposition" in resp.headers:
            del resp.headers["Content-Disposition"]
    except Exception:
        pass
    return resp


app.after_request(_clean_headers)


def call_deepseek(system_prompt, user_prompt, max_retries=2):
    if not DEEPSEEK_API_KEY:
        raise RuntimeError("DEEPSEEK_API_KEY 未配置，请在 .env 中设置")

    headers = {
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.7,
        "response_format": {"type": "json_object"},
    }

    last_err = None
    for attempt in range(max_retries + 1):
        try:
            resp = requests.post(
                DEEPSEEK_API_URL,
                headers=headers,
                json=payload,
                timeout=60,
            )
            if resp.status_code != 200:
                last_err = f"API HTTP {resp.status_code}: {resp.text[:200]}"
                time.sleep(1 + attempt)
                continue
            data = resp.json()
            content = data["choices"][0]["message"]["content"].strip()
            parsed = json.loads(content)
            return parsed
        except (requests.RequestException, json.JSONDecodeError, KeyError) as e:
            last_err = str(e)
            time.sleep(1 + attempt)
    raise RuntimeError(f"DeepSeek API 调用失败: {last_err}")


class BaseAgent:
    name = "BaseAgent"

    def system_prompt(self):
        return "你是一位专业的旅游规划助手，请用中文回复，并严格以 JSON 格式输出。"

    def user_prompt(self, destination, days, travel_date, budget, plan_type, context):
        return ""

    def default_result(self):
        return {}

    def run(self, destination, days, travel_date, budget, plan_type, context=None):
        context = context or {}
        try:
            result = call_deepseek(
                self.system_prompt(),
                self.user_prompt(destination, days, travel_date, budget, plan_type, context),
            )
            return {"status": "ok", "data": result}
        except Exception as e:
            return {"status": "error", "error": str(e), "data": self.default_result()}


class ScenicSpotAgent(BaseAgent):
    name = "景点Agent"

    def system_prompt(self):
        return (
            "你是专业的景点规划师。请根据用户输入生成每日行程。"
            "严格输出 JSON，结构为："
            '{"itinerary": [{"day": 1, "morning": "景点名+简介", "afternoon": "景点名+简介", "evening": "景点名+简介"}]}'
            "每个 morning/afternoon/evening 为字符串，包含景点名称和简短介绍。"
        )

    def user_prompt(self, destination, days, travel_date, budget, plan_type, context):
        return (
            f"目的地：{destination}，天数：{days}天，出行时间：{travel_date}，"
            f"预算：{budget}元，方案类型：{plan_type}。"
            f"请按方案类型风格生成 {days} 天的每日行程，每天包含上午、下午、晚上各 1 处核心景点。"
            "只输出 JSON，不要任何额外文字。"
        )

    def default_result(self):
        return {"itinerary": []}


class FoodAgent(BaseAgent):
    name = "美食Agent"

    def system_prompt(self):
        return (
            "你是专业的美食推荐师。请严格输出 JSON，结构为："
            '{"foods": [{"name": "菜名", "shop": "推荐店铺", "address": "地址", "price": "人均价格", "reason": "推荐理由"}]}'
            "至少推荐 5 项当地特色美食。"
        )

    def user_prompt(self, destination, days, travel_date, budget, plan_type, context):
        return (
            f"目的地：{destination}，天数：{days}天，方案类型：{plan_type}。"
            "请推荐至少 5 项当地特色美食，包含菜名、店铺、地址、人均价格、推荐理由。"
            "只输出 JSON，不要任何额外文字。"
        )

    def default_result(self):
        return {"foods": []}


class HotelAgent(BaseAgent):
    name = "酒店Agent"

    def system_prompt(self):
        return (
            "你是专业的酒店推荐师。请严格输出 JSON，结构为："
            '{"hotels": [{"name": "酒店名", "area": "所在区域", "price": "参考价格/晚", "reason": "推荐理由", "rating": "4.8"}]}'
            "至少推荐 3 家酒店（经济型/舒适型/高档型各 1 家）。"
        )

    def user_prompt(self, destination, days, travel_date, budget, plan_type, context):
        return (
            f"目的地：{destination}，天数：{days}天，预算：{budget}元，方案类型：{plan_type}。"
            "请推荐至少 3 家不同档次的酒店（经济型/舒适型/高档型），包含名称、区域、价格、理由、评分。"
            "只输出 JSON，不要任何额外文字。"
        )

    def default_result(self):
        return {"hotels": []}


class TrafficAgent(BaseAgent):
    name = "交通Agent"

    def system_prompt(self):
        return (
            "你是专业的交通规划师。请严格输出 JSON，结构为："
            '{"arrive": "到达目的地的主要方式（飞机/高铁等）", "local": "市内推荐交通方式", "inter_scenic": "景点间交通建议", "tips": "实用提示"}'
        )

    def user_prompt(self, destination, days, travel_date, budget, plan_type, context):
        return (
            f"目的地：{destination}，天数：{days}天，出行时间：{travel_date}，"
            f"预算：{budget}元，方案类型：{plan_type}。"
            "请从到达方式、市内交通、景点间交通、实用提示四个方面给出建议。"
            "只输出 JSON，不要任何额外文字。"
        )

    def default_result(self):
        return {"arrive": "", "local": "", "inter_scenic": "", "tips": ""}


class WeatherAgent(BaseAgent):
    name = "天气Agent"

    def system_prompt(self):
        return (
            "你是专业的天气分析师。请严格输出 JSON，结构为："
            '{"season": "季节描述", "clothing": "穿衣建议", "daily": ["第1天：天气 温度", "..."], "alerts": "预警/注意事项"}'
        )

    def user_prompt(self, destination, days, travel_date, budget, plan_type, context):
        return (
            f"目的地：{destination}，天数：{days}天，出行时间：{travel_date}。"
            "请根据该时间段给出季节、穿衣建议、每日天气（推断即可）和注意事项。"
            "只输出 JSON，不要任何额外文字。"
        )

    def default_result(self):
        return {"season": "", "clothing": "", "daily": [], "alerts": ""}


class BudgetAgent(BaseAgent):
    name = "预算Agent"

    def system_prompt(self):
        return (
            "你是专业的预算分析师。请严格输出 JSON，结构为："
            '{"items": [{"category": "住宿", "amount": 0, "detail": "说明"}], "total": 0, '
            '"user_budget": 0, "diff": 0, "advice": "结余/超支建议"}'
        )

    def user_prompt(self, destination, days, travel_date, budget, plan_type, context):
        return (
            f"目的地：{destination}，天数：{days}天，用户预算：{budget}元，方案类型：{plan_type}。"
            "请拆分住宿、餐饮、门票、交通、其他 5 项明细，给出预计总花费，"
            "并与用户预算对比（user_budget 填用户预算，diff = total - user_budget），给出建议。"
            "只输出 JSON，不要任何额外文字。"
        )

    def default_result(self):
        return {"items": [], "total": 0, "user_budget": 0, "diff": 0, "advice": "（生成失败）"}


class TimeAdviceAgent(BaseAgent):
    name = "时间建议Agent"

    def system_prompt(self):
        return (
            "你是专业的出行时间规划师。请严格输出 JSON，结构为："
            '{"best_months": "最佳出行月份", "peak_season": "旺季说明", "low_season": "淡季说明", "avoid_tips": "避坑提醒"}'
        )

    def user_prompt(self, destination, days, travel_date, budget, plan_type, context):
        return (
            f"目的地：{destination}，用户计划出行时间：{travel_date}。"
            "请给出最佳出行月份、淡旺季说明和避坑提醒。"
            "只输出 JSON，不要任何额外文字。"
        )

    def default_result(self):
        return {"best_months": "", "peak_season": "", "low_season": "", "avoid_tips": ""}


class SummaryAgent(BaseAgent):
    name = "汇总Agent"

    def system_prompt(self):
        return (
            "你是专业的旅游总结撰稿人。请严格输出 JSON，结构为："
            '{"summary": "一段 150-300 字的中文总结，描述本次旅行的亮点和整体观感。"}'
        )

    def user_prompt(self, destination, days, travel_date, budget, plan_type, context):
        ctx = json.dumps(context, ensure_ascii=False) if context else ""
        return (
            f"目的地：{destination}，天数：{days}天，出行时间：{travel_date}，"
            f"预算：{budget}元，方案类型：{plan_type}。"
            f"参考各Agent结果（简要）：{ctx[:1500]}"
            "请生成一段 150-300 字的中文总结，作为本次旅游攻略的开头语。"
            "只输出 JSON，不要任何额外文字。"
        )

    def default_result(self):
        return {"summary": "（生成失败）"}


AGENT_CLASSES = [
    ScenicSpotAgent,
    FoodAgent,
    HotelAgent,
    TrafficAgent,
    WeatherAgent,
    BudgetAgent,
    TimeAdviceAgent,
]


@app.route("/")
def index():
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "static", "index.html"), "r", encoding="utf-8") as f:
        return Response(f.read(), status=200, content_type="text/html; charset=utf-8")


@app.route("/api/plan", methods=["POST"])
def plan():
    try:
        body = request.get_json(force=True, silent=True) or {}
    except Exception:
        body = {}

    destination = (body.get("destination") or "").strip()
    days_raw = body.get("days")
    travel_date = (body.get("travel_date") or "").strip()
    budget = body.get("budget")
    plan_type = (body.get("plan_type") or "深度体验型").strip()

    try:
        days = int(days_raw)
    except (TypeError, ValueError):
        days = 0

    if not destination:
        return jsonify({"success": False, "error": "请输入目的地"}), 400
    if days <= 0 or days > 30:
        return jsonify({"success": False, "error": "天数应为 1-30 之间的整数"}), 400
    if not travel_date:
        return jsonify({"success": False, "error": "请输入出行时间"}), 400

    try:
        budget_val = int(budget) if budget not in (None, "", "null", "undefined") else None
    except (TypeError, ValueError):
        budget_val = None

    params = {
        "destination": destination,
        "days": days,
        "travel_date": travel_date,
        "budget": budget_val,
        "plan_type": plan_type,
    }

    agent_results = {}
    errors = []

    def run_agent(cls):
        inst = cls()
        res = inst.run(
            destination, days, travel_date,
            budget_val if budget_val is not None else "不设",
            plan_type, {},
        )
        return cls.name, res

    with ThreadPoolExecutor(max_workers=8) as executor:
        future_map = {executor.submit(run_agent, cls): cls for cls in AGENT_CLASSES}
        for fut in as_completed(future_map):
            name, res = fut.result()
            if res.get("status") == "ok":
                agent_results[name] = res.get("data") or {}
            else:
                errors.append(f"{name}: {res.get('error', '未知错误')}")
                agent_results[name] = (future_map[fut]().default_result())

    summary_agent = SummaryAgent()
    summary_ctx = {k: v for k, v in agent_results.items()}
    sum_res = summary_agent.run(
        destination, days, travel_date,
        budget_val if budget_val is not None else "不设",
        plan_type, summary_ctx,
    )
    if sum_res.get("status") == "ok":
        agent_results["汇总Agent"] = sum_res.get("data") or {}
    else:
        errors.append(f"汇总Agent: {sum_res.get('error', '未知错误')}")
        agent_results["汇总Agent"] = summary_agent.default_result()

    response = {
        "success": True,
        "params": params,
        "data": {
            "summary": agent_results.get("汇总Agent", {}).get("summary", ""),
            "itinerary": agent_results.get("景点Agent", {}).get("itinerary", []),
            "foods": agent_results.get("美食Agent", {}).get("foods", []),
            "hotels": agent_results.get("酒店Agent", {}).get("hotels", []),
            "traffic": agent_results.get("交通Agent", {}),
            "weather": agent_results.get("天气Agent", {}),
            "budget": agent_results.get("预算Agent", {}),
            "time_advice": agent_results.get("时间建议Agent", {}),
        },
    }
    if errors:
        response["warnings"] = errors

    return jsonify(response)


@app.route("/api/health")
def health():
    return jsonify({"ok": True, "has_key": bool(DEEPSEEK_API_KEY)})


if __name__ == "__main__":
    if not DEEPSEEK_API_KEY:
        print("[警告] 未检测到 DEEPSEEK_API_KEY，请配置 .env 文件。")
    os.makedirs("static", exist_ok=True)

    # 关键修复：BaseHTTPRequestHandler.send_response 会强制写一个 Date 头，
    # 而 Flask/Werkzeug 又在 Response 层再写一个 → 浏览器收到两个 Date 头，
    # 触发 Chromium 严格校验 → net::ERR_ABORTED。这里用 send_response_only 替代。
    try:
        from http.server import BaseHTTPRequestHandler

        def _patched_send_response(self, code, message=None):
            self.send_response_only(code, message)

        BaseHTTPRequestHandler.send_response = _patched_send_response
    except Exception:
        pass

    try:
        from wsgiref.simple_server import make_server, WSGIRequestHandler

        class _AppHandler(WSGIRequestHandler):
            # 用 HTTP/1.1 以便 keep-alive 与现代浏览器兼容
            protocol_version = "HTTP/1.1"
            server_version = "FlaskApp/1.0"

            def log_message(self, format, *args):
                return

        httpd = make_server("127.0.0.1", 5000, app, handler_class=_AppHandler)
        print(" * Running on http://127.0.0.1:5000  (CTRL+C to quit)")
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    except Exception:
        # 回退：仍用 flask 内置启动
        app.run(host="127.0.0.1", port=5000, debug=False)
