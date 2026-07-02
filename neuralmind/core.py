"""NeuralMind — the main class.

Persistent semantic memory for AI coding agents. Indexes code with
branch isolation, serves targeted context on demand.

Usage:
    nm = NeuralMind(repo_path="/path/to/repo")
    nm.index_current()            # index only branch-changed files
    nm.index_full()               # index entire repo
    results = nm.query("auth middleware refactor")
    context = nm.format_context(results)
"""

import os
import json
import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import NeuralMindConfig
from .embedder import create_embedder, EmbedderBase
from .indexer import GitIndexer
from .query import QueryResult, QueryEngine


class NeuralMind:
    """Persistent semantic memory over a codebase."""

    def __init__(
        self,
        repo_path: str = ".",
        config: Optional[NeuralMindConfig] = None,
        embedder: Optional[EmbedderBase] = None,
    ):
        self.config = config or NeuralMindConfig(repo_path=repo_path)
        self.repo_path = Path(self.config.repo_path).resolve()
        self.index_path = self.repo_path / self.config.index_path
        self.index_path.mkdir(parents=True, exist_ok=True)

        # Embedder
        self.embedder = embedder or create_embedder(self.config)

        # Git indexer
        self.indexer = GitIndexer(self.config)
        self._current_branch = ""

        # Query engine (lazy init with branch)
        self._query_engine: Optional[QueryEngine] = None

        # Vector store — uses LanceDB if available, else JSON-file fallback
        self._db = self._init_db()

    def _init_db(self):
        """Initialize the vector store (LanceDB preferred, JSON fallback)."""
        try:
            import lancedb
            db_path = str(self.index_path / "vectors.lancedb")
            db = lancedb.connect(db_path)
            return db
        except ImportError:
            return None

    def _get_table(self, table_name: str = "chunks"):
        """Get or create a LanceDB table."""
        if self._db is None:
            return None
        try:
            import lancedb
            from lancedb.pydantic import LanceModel
            # We don't define a static schema — use dynamic
            return self._db.open_table(table_name)
        except Exception:
            return None

    def _create_table(self, table_name: str = "chunks"):
        """Create a new LanceDB table with schema matching the embedder dimension."""
        if self._db is None:
            return None
        try:
            import lancedb
            import pyarrow as pa
            dim = self.embedder.dimension
            schema = pa.schema([
                pa.field("vector", pa.list_(pa.float32(), dim)),
                pa.field("file_path", pa.string()),
                pa.field("branch", pa.string()),
                pa.field("chunk_index", pa.int32()),
                pa.field("content_hash", pa.string()),
                pa.field("snippet", pa.string()),
                pa.field("metadata", pa.string()),
            ])
            return self._db.create_table(table_name, schema=schema, exist_ok=True)
        except Exception as e:
            print(f"Warning: could not create LanceDB table: {e}")
            return None

    @property
    def current_branch(self) -> str:
        """Get current branch, caching to avoid repeated git calls."""
        if not self._current_branch:
            try:
                self._current_branch = self.indexer.current_branch()
            except RuntimeError:
                self._current_branch = "unknown"
        return self._current_branch

    def _chunk_and_embed(self, file_path: str, content: str) -> List[Dict[str, Any]]:
        """Chunk a file and compute embeddings for each chunk."""
        chunks = self.indexer.chunk_text(
            content, max_size=self.config.chunk_size, overlap=self.config.chunk_overlap
        )
        if not chunks:
            return []

        texts = [c[0] for c in chunks]
        vectors = self.embedder.embed(texts)

        records = []
        for (chunk_text, line_start), vector in zip(chunks, vectors):
            content_hash = hashlib.sha256(chunk_text.encode()).hexdigest()[:16]
            records.append({
                "vector": vector,
                "file_path": file_path,
                "branch": self.current_branch,
                "chunk_index": line_start,
                "content_hash": content_hash,
                "snippet": chunk_text[:200],
                "metadata": json.dumps({
                    "file_path": file_path,
                    "branch": self.current_branch,
                    "line_start": line_start,
                }),
            })
        return records

    def _index_files(self, files: List[str]) -> int:
        """Index a list of files into the vector store. Returns count."""
        if not files:
            return 0

        table = self._get_table()
        if table is None:
            # Try creating it
            table = self._create_table()
        if table is None:
            # Fallback: JSON file indexing
            return self._index_files_json(files)

        records = []
        for rel_path in files:
            content = self.indexer.file_content(rel_path)
            if not content.strip():
                continue
            # Skip binary-looking files
            if "\0" in content:
                continue
            try:
                chunk_records = self._chunk_and_embed(rel_path, content)
                records.extend(chunk_records)
            except Exception as e:
                print(f"  Warning: error indexing {rel_path}: {e}")
                continue

        if records:
            table.add(records)
        return len(records)

    def _index_files_json(self, files: List[str]) -> int:
        """Fallback: JSON-based index (no external deps)."""
        index_file = self.index_path / "index.json"
        if index_file.exists():
            with open(index_file) as f:
                index = json.load(f)
        else:
            index = {}

        count = 0
        for rel_path in files:
            content = self.indexer.file_content(rel_path)
            if not content.strip() or "\0" in content:
                continue
            # Store a searchable text representation
            lines = content.split("\n")
            index[rel_path] = {
                "branch": self.current_branch,
                "hash": hashlib.sha256(content.encode()).hexdigest()[:16],
                "line_count": len(lines),
                "extension": Path(rel_path).suffix,
                "snippet": content[:500],
            }
            count += 1

        with open(index_file, "w") as f:
            json.dump(index, f, indent=2)
        return count

    # ─── Public API ────────────────────────────────────────────────

    def index_current(self) -> int:
        """Index only files changed on the current branch vs default.

        This is the primary entry point for daily use.
        Returns number of files indexed.
        """
        print(f"[NeuralMind] Branch: {self.current_branch}")
        try:
            files = self.indexer.changed_files()
        except RuntimeError:
            print("  Not a git repo or no base branch — falling back to full index")
            files = self.indexer.all_files()

        if not files:
            print("  No changed files to index")
            return 0

        print(f"  Indexing {len(files)} files...")
        count = self._index_files(files)
        print(f"  Indexed {count} chunks across {len(files)} files")
        return count

    def index_full(self) -> int:
        """Index the entire repository (full scan).

        Use for initial setup or after switching branches.
        """
        files = self.indexer.all_files()
        print(f"[NeuralMind] Full index: {len(files)} files...")
        count = self._index_files(files)
        print(f"  Indexed {count} chunks")
        return count

    def query(self, query_text: str, n: int = None) -> List[QueryResult]:
        """Search the index with branch-aware boosting.

        Args:
            query_text: Natural language query (what the agent is about to do).
            n: Max results (default: config.max_results).

        Returns:
            List of QueryResult sorted by relevance (boosted).
        """
        if n is None:
            n = self.config.max_results

        # 1. Embed the query
        query_vec = self.embedder.embed([query_text])[0]

        # 2. Search LanceDB
        table = self._get_table()
        if table is not None:
            try:
                results = table.search(query_vec).limit(n * 2).to_list()
            except Exception:
                results = self._json_search(query_text)
        else:
            results = self._json_search(query_text)

        # 3. Convert to QueryResult
        parsed = []
        for r in results:
            branch = r.get("branch", "")
            file_path = r.get("file_path", "")
            if not file_path:
                continue
            parsed.append(QueryResult(
                file_path=file_path,
                score=float(r.get("_distance", 1.0) if "_distance" in r else r.get("score", 0.5)),
                branch=branch,
                chunk_index=r.get("chunk_index", 0),
                snippet=r.get("snippet", ""),
            ))

        # 4. Branch-boost and re-sort
        engine = QueryEngine(self.config, self.current_branch)
        boosted = engine.boost_results(parsed)
        return boosted[:n]

    def _json_search(self, query_text: str) -> List[Dict]:
        """Fallback: simple keyword search on JSON index."""
        index_file = self.index_path / "index.json"
        if not index_file.exists():
            return []

        with open(index_file) as f:
            index = json.load(f)

        # Simple relevance: count query word matches in file paths and snippets
        query_lower = query_text.lower()
        query_words = set(query_lower.split())

        scored = []
        for fpath, meta in index.items():
            score = 0
            # Path match: file name is important
            path_lower = fpath.lower()
            score += sum(2 for w in query_words if w in path_lower)
            # Snippet match
            score += sum(0.5 for w in query_words if w in meta.get("snippet", "").lower())
            # Extension heuristic
            ext = meta.get("extension", "")
            if ext in (".py", ".js", ".ts", ".go", ".rs") and "code" in query_lower:
                score += 0.5
            if ext in (".yaml", ".yml", ".toml", ".json") and "config" in query_lower:
                score += 0.5

            if score > 0:
                scored.append({
                    "file_path": fpath,
                    "branch": meta.get("branch", ""),
                    "score": score,
                    "snippet": meta.get("snippet", ""),
                    "chunk_index": 0,
                })

        scored.sort(key=lambda r: r["score"], reverse=True)
        return scored[: self.config.max_results * 2]

    def format_context(self, results: List[QueryResult], max_files: int = 5) -> str:
        """Format results as a compact context block for LLM injection."""
        return QueryEngine.format_context(results, max_files)

    def stats(self) -> Dict[str, Any]:
        """Return index statistics."""
        table = self._get_table()
        if table is not None:
            try:
                count = table.count_rows()
            except Exception:
                count = 0
        else:
            index_file = self.index_path / "index.json"
            if index_file.exists():
                with open(index_file) as f:
                    count = len(json.load(f))
            else:
                count = 0

        return {
            "repo": str(self.repo_path),
            "branch": self.current_branch,
            "index_path": str(self.index_path),
            "chunks": count,
            "embedder": self.embedder.__class__.__name__,
            "dimension": self.embedder.dimension,
        }
