"""知乎文章抓取模块

知乎有反爬机制，直接请求会被403。这里采用两种策略：
1. 通过搜索引擎间接获取文章链接
2. 使用 httpx 模拟浏览器请求抓取文章内容

注意：生产环境建议使用 Selenium/Playwright 或知乎 API（需登录态）
"""

import json
import re
import time

import httpx

from data.db import get_connection

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Referer": "https://www.zhihu.com/",
}


def fetch_author_articles(author_id: str, author_name: str, limit: int = 20) -> list[dict]:
    """通过知乎 API 获取作者的文章列表"""
    articles = []
    url = f"https://www.zhihu.com/api/v4/members/{author_id}/articles"
    params = {"include": "data[*].title,url,excerpt,created,updated,content", "offset": 0, "limit": limit}

    try:
        with httpx.Client(headers=HEADERS, follow_redirects=True, timeout=15) as client:
            resp = client.get(url, params=params)
            if resp.status_code == 200:
                data = resp.json()
                for item in data.get("data", []):
                    articles.append({
                        "author_id": author_id,
                        "author_name": author_name,
                        "title": item.get("title", ""),
                        "url": item.get("url", ""),
                        "content": _clean_html(item.get("content", "")),
                        "publish_date": item.get("created", ""),
                    })
                print(f"[zhihu] 通过API获取 {author_name} 文章 {len(articles)} 篇")
            else:
                print(f"[zhihu] API请求失败 ({resp.status_code})，尝试备用方案")
                articles = _fetch_via_answers(author_id, author_name, client, limit)
    except Exception as e:
        print(f"[zhihu] 获取 {author_name} 文章失败: {e}")

    return articles


def _fetch_via_answers(author_id: str, author_name: str, client: httpx.Client, limit: int) -> list[dict]:
    """备用：获取作者的回答"""
    articles = []
    url = f"https://www.zhihu.com/api/v4/members/{author_id}/answers"
    params = {"include": "data[*].content,question.title", "offset": 0, "limit": limit}

    try:
        resp = client.get(url, params=params)
        if resp.status_code == 200:
            data = resp.json()
            for item in data.get("data", []):
                question = item.get("question", {})
                articles.append({
                    "author_id": author_id,
                    "author_name": author_name,
                    "title": question.get("title", ""),
                    "url": f"https://www.zhihu.com/question/{question.get('id')}/answer/{item.get('id')}",
                    "content": _clean_html(item.get("content", "")),
                    "publish_date": str(item.get("created_time", "")),
                })
            print(f"[zhihu] 通过回答API获取 {author_name} 内容 {len(articles)} 条")
    except Exception as e:
        print(f"[zhihu] 获取 {author_name} 回答失败: {e}")

    return articles


def _clean_html(html: str) -> str:
    """简单清理HTML标签，保留文本内容"""
    if not html:
        return ""
    text = re.sub(r"<[^>]+>", "", html)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def save_articles(articles: list[dict]) -> int:
    """保存文章到数据库，返回新增数量"""
    conn = get_connection()
    new_count = 0
    for article in articles:
        try:
            conn.execute(
                """INSERT OR IGNORE INTO articles (author_id, author_name, title, url, content, publish_date)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    article["author_id"],
                    article["author_name"],
                    article["title"],
                    article["url"],
                    article["content"],
                    article["publish_date"],
                ),
            )
            if conn.total_changes:
                new_count += 1
        except Exception as e:
            print(f"[zhihu] 保存文章失败: {e}")
    conn.commit()
    conn.close()
    return new_count


def get_unanalyzed_articles() -> list[dict]:
    """获取未分析的文章"""
    conn = get_connection()
    rows = conn.execute("SELECT * FROM articles WHERE analyzed = 0 AND content != ''").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def mark_article_analyzed(article_id: int):
    conn = get_connection()
    conn.execute("UPDATE articles SET analyzed = 1 WHERE id = ?", (article_id,))
    conn.commit()
    conn.close()
