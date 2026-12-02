"""Test defaults: no model downloads, local SQLite files, no outside services."""
import os

os.environ.setdefault("EMBEDDER", "hash")
os.environ.setdefault("RERANKER", "overlap")
os.environ.setdefault("KB_DATABASE_URL", "sqlite:///./.test_kb.db")
