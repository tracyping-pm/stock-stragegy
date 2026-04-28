"""DeepSeek API 文章分析模块 - 从博主文章中提取投资策略和推荐标的"""

import json
import re

import httpx

from config.settings import settings
from data.db import get_connection
from data.zhihu_fetcher import get_unanalyzed_articles, mark_article_analyzed

DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"

SYSTEM_PROMPT = """你是一个专业的价值投资分析助手。你需要从投资博主的文章中提取结构化的投资知识。

请从文章中提取以下信息，以JSON格式返回：

{
  "stock_picks": [
    {
      "stock_code": "6位股票代码（如600519）",
      "stock_name": "股票名称",
      "action": "buy|sell|hold|watch",
      "reason": "推荐理由",
      "confidence": 0.0-1.0
    }
  ],
  "strategy_insights": [
    {
      "category": "stock_pick|valuation|position|timing|risk",
      "content": "策略要点描述",
      "applicable_codes": ["相关股票代码"]
    }
  ],
  "market_view": "对当前市场的整体判断（看多/看空/中性）",
  "key_metrics": {
    "pe_range": "提到的PE区间",
    "target_industries": ["提到的看好行业"],
    "risk_warnings": ["提到的风险提示"]
  }
}

注意：
- 只提取文章中明确提到的信息，不要推测
- 股票代码必须是A股或港股代码
- 如果文章不涉及具体股票推荐，stock_picks 可以为空
- confidence 基于作者表达的确定程度
- 如果文章内容不是投资相关的，返回空的结构
"""


def analyze_article(article: dict) -> dict | None:
    """用 DeepSeek API 分析单篇文章"""
    if not settings.deepseek_api_key:
        print("[analyzer] 未配置 DEEPSEEK_API_KEY，跳过AI分析")
        return None

    content = article.get("content", "")
    if not content or len(content) < 50:
        return None

    # 截断过长的文章
    if len(content) > 8000:
        content = content[:8000] + "...(截断)"

    try:
        resp = httpx.post(
            DEEPSEEK_API_URL,
            headers={
                "Authorization": f"Bearer {settings.deepseek_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.deepseek_model,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": f"请分析以下投资文章（作者: {article['author_name']}）：\n\n标题: {article['title']}\n\n{content}",
                    },
                ],
                "max_tokens": 2000,
                "temperature": 0.3,
            },
            timeout=60,
        )
        resp.raise_for_status()
        data = resp.json()

        response_text = data["choices"][0]["message"]["content"]

        # 提取JSON
        json_match = re.search(r"\{[\s\S]*\}", response_text)
        if json_match:
            return json.loads(json_match.group())
    except Exception as e:
        print(f"[analyzer] DeepSeek API 分析失败: {e}")

    return None


def analyze_and_save():
    """分析所有未处理的文章并保存结果"""
    articles = get_unanalyzed_articles()
    if not articles:
        print("[analyzer] 没有需要分析的新文章")
        return

    print(f"[analyzer] 待分析文章: {len(articles)} 篇")
    conn = get_connection()

    for article in articles:
        result = analyze_article(article)
        if result is None:
            mark_article_analyzed(article["id"])
            continue

        # 保存策略知识
        for insight in result.get("strategy_insights", []):
            codes = ",".join(insight.get("applicable_codes", []))
            conn.execute(
                """INSERT INTO strategy_knowledge (author_id, article_id, category, content, stock_codes)
                   VALUES (?, ?, ?, ?, ?)""",
                (article["author_id"], article["id"], insight["category"], insight["content"], codes),
            )

        # 保存选股推荐为高置信度的策略知识
        for pick in result.get("stock_picks", []):
            conn.execute(
                """INSERT INTO strategy_knowledge
                   (author_id, article_id, category, content, stock_codes, confidence)
                   VALUES (?, ?, 'stock_pick', ?, ?, ?)""",
                (
                    article["author_id"],
                    article["id"],
                    f"{pick['action']}: {pick['stock_name']} - {pick['reason']}",
                    pick.get("stock_code", ""),
                    pick.get("confidence", 0.5),
                ),
            )

        mark_article_analyzed(article["id"])
        print(f"[analyzer] 已分析: {article['title']}")

    conn.commit()
    conn.close()


def get_ai_recommended_stocks() -> list[dict]:
    """获取AI从文章中提取的推荐股票"""
    conn = get_connection()
    rows = conn.execute(
        """SELECT stock_codes, content, confidence, author_id
           FROM strategy_knowledge
           WHERE category = 'stock_pick' AND stock_codes != ''
           ORDER BY extracted_at DESC
           LIMIT 50"""
    ).fetchall()
    conn.close()

    recommendations = []
    for row in rows:
        codes = row["stock_codes"].split(",")
        for code in codes:
            code = code.strip()
            if code and len(code) == 6:
                recommendations.append({
                    "stock_code": code,
                    "reason": row["content"],
                    "confidence": row["confidence"],
                    "author_id": row["author_id"],
                })
    return recommendations
