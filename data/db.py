"""SQLite 数据库管理 - 存储文章、策略知识和交易信号"""

import sqlite3
from pathlib import Path

from config.settings import settings


def get_connection() -> sqlite3.Connection:
    db_path = Path(settings.db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author_id TEXT NOT NULL,
            author_name TEXT NOT NULL,
            title TEXT NOT NULL,
            url TEXT UNIQUE NOT NULL,
            content TEXT,
            publish_date TEXT,
            fetched_at TEXT DEFAULT (datetime('now')),
            analyzed INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS strategy_knowledge (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author_id TEXT NOT NULL,
            article_id INTEGER REFERENCES articles(id),
            category TEXT NOT NULL,  -- 'stock_pick' | 'valuation' | 'position' | 'timing' | 'risk'
            content TEXT NOT NULL,
            stock_codes TEXT,  -- 逗号分隔的股票代码
            confidence REAL DEFAULT 0.5,
            extracted_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS stock_scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            stock_code TEXT NOT NULL,
            stock_name TEXT NOT NULL,
            strategy_name TEXT NOT NULL,  -- 'mr_dang' | 'ot_father' | 'crocodile'
            score REAL NOT NULL,
            details TEXT,  -- JSON: 各维度得分明细
            scored_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS trade_signals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            stock_code TEXT NOT NULL,
            stock_name TEXT NOT NULL,
            signal_type TEXT NOT NULL,  -- 'buy' | 'sell' | 'hold' | 'watch'
            combined_score REAL NOT NULL,
            mr_dang_score REAL,
            ot_father_score REAL,
            reason TEXT NOT NULL,
            price_at_signal REAL,
            notified INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now'))
        );

        CREATE INDEX IF NOT EXISTS idx_articles_author ON articles(author_id);
        CREATE INDEX IF NOT EXISTS idx_signals_notified ON trade_signals(notified);
        CREATE INDEX IF NOT EXISTS idx_scores_stock ON stock_scores(stock_code, strategy_name);
    """)
    conn.close()
