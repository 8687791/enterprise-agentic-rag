"""Unit tests for chunking, tool validation, and RRF retrieval logic."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agent_graph import execute_tool
from src.chunker import chunk_markdown
from src.retriever import tokenize_zh


def test_chunk_markdown_preserves_metadata_and_sections():
    md = """---
title: 测试手册
tags: [k8s, sre]
---
## 现象
容器退出码 137 表示 OOMKill。

## 处置
上调内存限制并检查泄漏。
"""
    chunks = chunk_markdown(md, doc_id="test_doc", max_chars=200, overlap_chars=20)
    assert len(chunks) == 2
    assert chunks[0].title == "测试手册"
    assert chunks[0].section == "现象"
    assert "k8s" in chunks[0].tags
    assert "测试手册" in chunks[1].retrieval_text


def test_tokenize_zh_keeps_error_codes():
    toks = tokenize_zh("排查 ERR_OOM_137 导致 MySQL 死锁")
    joined = " ".join(toks)
    assert "err_oom_137" in joined or "oom" in joined
    assert "mysql" in joined


def test_tool_runbook_lookup_and_validation():
    ok, out, err = execute_tool("lookup_runbook_code", {"error_code": "err_oom_137"})
    assert ok is True and out["found"] is True and out["component"] == "Kubernetes"

    ok2, _, err2 = execute_tool("lookup_runbook_code", {"error_code": "x"})
    assert ok2 is False and "Schema validation error" in err2


def test_tool_sla_budget_calculation():
    ok, out, _ = execute_tool("calculate_sla_budget", {"slo_percent": 99.95, "window_days": 30})
    assert ok is True
    assert abs(out["allowed_downtime_minutes"] - 21.6) < 0.05

    ok_bad, _, err_bad = execute_tool("calculate_sla_budget", {"slo_percent": 150.0})
    assert ok_bad is False and "Schema validation error" in err_bad
