# ✈️ AI 旅游规划师

一个基于 **Flask + DeepSeek API** 的多智能体旅游攻略生成系统。由 8 个独立 Agent 协同工作，分别负责景点、美食、酒店、交通、天气、预算、时间建议和总结。

## 📁 项目结构

```
travel_planner_2/
├── app.py                  # Flask 后端 + 8 个 Agent 类
├── static/
│   └── index.html          # 前端页面（内嵌 CSS/JS）
├── requirements.txt        # Python 依赖
├── .env.example            # 环境变量示例
├── .env                    # 实际配置（自行创建）
└── README.md
```

## 🚀 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置 API Key

复制 `.env.example` 为 `.env`，并填入你的 DeepSeek API Key：

```
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxxxxxx
```

> API Key 可在 [DeepSeek 开放平台](https://platform.deepseek.com/) 申请获取。

### 3. 启动服务

```bash
python app.py
```

### 4. 访问页面

打开浏览器访问：**http://127.0.0.1:5000**

## 🤖 多智能体架构

| Agent | 职责 | 返回字段 |
|-------|------|---------|
| 景点Agent | 生成每日行程（上午/下午/晚上景点） | `itinerary` |
| 美食Agent | 推荐当地特色美食 | `foods` |
| 酒店Agent | 推荐不同档次酒店 | `hotels` |
| 交通Agent | 到达方式 + 市内 + 景点间交通 | `traffic` |
| 天气Agent | 季节、穿衣建议、每日预报 | `weather` |
| 预算Agent | 明细拆分 + 预算对比 | `budget` |
| 时间建议Agent | 最佳月份、淡旺季、避坑 | `time_advice` |
| 汇总Agent | 生成整体总结文字 | `summary` |

### 调度流程

```
用户请求 → POST /api/plan
   ↓
主控 Agent → 并行调用 7 个专题 Agent（线程池）
   ↓
汇总 Agent → 基于以上结果生成总结
   ↓
返回 JSON → 前端渲染
```

## 🔌 API 文档

### `POST /api/plan`

**请求体（JSON）：**

```json
{
  "destination": "北京",
  "days": 3,
  "travel_date": "7月",
  "budget": 2000,
  "plan_type": "深度体验型"
}
```

- `destination`：目的地（必填）
- `days`：天数，1-30 整数（必填）
- `travel_date`：出行时间，如 "7月"（必填）
- `budget`：预算（元），可选
- `plan_type`：方案类型，枚举：深度体验型 / 美食探索型 / 休闲放松型 / 历史文化型 / 亲子家庭型（默认深度体验型）

**响应（JSON）：**

```json
{
  "success": true,
  "params": { ... },
  "data": {
    "summary": "本次旅行…",
    "itinerary": [{"day": 1, "morning": "…", "afternoon": "…", "evening": "…"}],
    "foods": [{"name": "…", "shop": "…", "address": "…", "price": "…", "reason": "…"}],
    "hotels": [{"name": "…", "area": "…", "price": "…", "reason": "…", "rating": "…"}],
    "traffic": {"arrive": "…", "local": "…", "inter_scenic": "…", "tips": "…"},
    "weather": {"season": "…", "clothing": "…", "daily": ["…"], "alerts": "…"},
    "budget": {"items": [...], "total": 0, "user_budget": 0, "diff": 0, "advice": "…"},
    "time_advice": {"best_months": "…", "peak_season": "…", "low_season": "…", "avoid_tips": "…"}
  },
  "warnings": ["异常提示（如有）"]
}
```

## 🎨 前端功能

- 输入框：目的地、天数、出行时间、预算（可选）
- 5 个方案按钮：默认选中「深度体验型」
- 8 个快速填充芯片：一键填入热门目的地预设
- 加载动画：提交时显示 8 位智能体协同提示
- 结果区：行程总览、酒店推荐、每日行程、美食推荐、交通方案、预算分析（明细表格 + 超支/结余对比）、天气信息、出行时间建议

## 📝 说明

- 每个 Agent 独立调用一次 DeepSeek API（共 8 次），使用 `deepseek-chat` 模型，并通过 `response_format: json_object` 强制返回 JSON。
- 所有 Agent 继承 `BaseAgent`，统一 `run(destination, days, travel_date, budget, plan_type, context)` 接口。
- API 调用异常时会返回默认数据，并在响应的 `warnings` 字段中提示失败的 Agent，保证前端可正常渲染。
- 由于 AI 生成内容具有随机性，同一份输入多次请求可能得到不同结果。

## ⚠️ 常见问题

| 现象 | 原因 | 解决 |
|------|------|------|
| 启动时提示「DEEPSEEK_API_KEY 未配置」 | `.env` 文件缺失或 Key 未填 | 填写正确 Key 后重启 |
| 返回全部是「生成失败」 | API Key 无效或网络不通 | 检查 Key / 网络连接 |
| 页面打开空白 | 前端静态文件路径问题 | 确认 `static/index.html` 存在 |

## 📜 License

MIT
