"""Central configuration for enterprise-agentic-rag."""
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CORPUS_DIR = PROJECT_ROOT / "data" / "corpus"
BENCHMARK_PATH = PROJECT_ROOT / "data" / "eval_benchmark.json"
INDEX_DIR = PROJECT_ROOT / "data" / "index"
DB_PATH = PROJECT_ROOT / "data" / "rag_ops.db"

EMBED_MODEL = os.getenv("RAG_EMBED_MODEL", "BAAI/bge-small-zh-v1.5")
RERANK_MODEL = os.getenv("RAG_RERANK_MODEL", "BAAI/bge-reranker-base")

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3.6:27b-mtp-q4_K_M")
LLM_TIMEOUT_SEC = int(os.getenv("RAG_LLM_TIMEOUT", "120"))

CHUNK_MAX_CHARS = int(os.getenv("RAG_CHUNK_MAX_CHARS", "520"))
CHUNK_OVERLAP_CHARS = int(os.getenv("RAG_CHUNK_OVERLAP_CHARS", "80"))

BM25_TOP_K = 15
DENSE_TOP_K = 15
RRF_K = 60
RRF_TOP_K = 10
RERANK_TOP_K = 5

# Threshold calibrated on 80-query Calibration split (60 docs / 152 chunks, incl. hard near-domain OOK)
RERANK_MIN_SIGMOID = float(os.getenv("RAG_RERANK_MIN_SIGMOID", "0.73"))
MAX_AGENT_STEPS = int(os.getenv("RAG_MAX_AGENT_STEPS", "4"))
