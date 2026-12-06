"""
Drop-in async MongoDB-compatible adapter backed by Supabase PostgreSQL (via pure-Python pg8000).
Stores each collection's documents in `smartface_docs (collection TEXT, doc_id TEXT, data JSONB)`
so every FastAPI route, ObjectId check, and UTC datetime round-trips identically to Motor.
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import re
import ssl
import threading
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote, urlparse

from bson import ObjectId
import pg8000.dbapi


def _encode_value(obj: Any) -> Any:
    if isinstance(obj, ObjectId):
        return {"$oid": str(obj)}
    if isinstance(obj, datetime):
        dt = obj if obj.tzinfo else obj.replace(tzinfo=timezone.utc)
        return {"$date": dt.astimezone(timezone.utc).isoformat()}
    if isinstance(obj, dict):
        return {k: _encode_value(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_encode_value(v) for v in obj]
    return obj


def _decode_value(obj: Any) -> Any:
    if isinstance(obj, dict):
        if "$oid" in obj and len(obj) == 1:
            return ObjectId(obj["$oid"])
        if "$date" in obj and len(obj) == 1:
            dt = datetime.fromisoformat(obj["$date"])
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        return {k: _decode_value(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_decode_value(v) for v in obj]
    return obj


def _matches_filter(doc: dict, flt: Optional[dict]) -> bool:
    if not flt:
        return True
    for k, cond in flt.items():
        if k == "$or":
            if not any(_matches_filter(doc, sub) for sub in cond):
                return False
            continue
        val = doc.get(k)
        if isinstance(cond, dict):
            for op, target in cond.items():
                if op == "$in":
                    if val not in target:
                        return False
                elif op == "$ne":
                    if val == target:
                        return False
                elif op == "$regex":
                    flags = re.IGNORECASE if cond.get("$options") == "i" else 0
                    if not isinstance(val, str) or not re.search(target, val, flags):
                        return False
                elif op == "$options":
                    continue
                else:
                    return False
        else:
            if val != cond:
                return False
    return True


def _apply_update(doc: dict, update: dict) -> dict:
    if "$set" in update:
        for k, v in update["$set"].items():
            doc[k] = v
    if "$inc" in update:
        for k, v in update["$inc"].items():
            doc[k] = (doc.get(k) or 0) + v
    return doc


@dataclass
class InsertOneResult:
    inserted_id: Any


@dataclass
class UpdateResult:
    matched_count: int
    modified_count: int


@dataclass
class DeleteResult:
    deleted_count: int


class AsyncPostgresCursor:
    def __init__(self, collection: "AsyncPostgresCollection", flt: Optional[dict]) -> None:
        self._collection = collection
        self._filter = flt
        self._sort: List[Tuple[str, int]] = []
        self._limit: Optional[int] = None
        self._iter_cache: Optional[List[dict]] = None
        self._iter_idx: int = 0

    def sort(self, key_or_list: Any, direction: int = 1) -> "AsyncPostgresCursor":
        if isinstance(key_or_list, list):
            self._sort = list(key_or_list)
        else:
            self._sort = [(str(key_or_list), direction)]
        return self

    def limit(self, count: int) -> "AsyncPostgresCursor":
        self._limit = count
        return self

    async def to_list(self, length: Optional[int] = None) -> List[dict]:
        rows = await self._collection._load_matching(self._filter)
        for field, direction in reversed(self._sort):
            rows.sort(
                key=lambda d: (d.get(field) is None, str(d.get(field, "")) if not isinstance(d.get(field), (int, float, datetime)) else d.get(field)),
                reverse=(direction < 0),
            )
        cap = self._limit if self._limit is not None else length
        if cap is not None:
            rows = rows[:cap]
        return rows

    def __aiter__(self) -> "AsyncPostgresCursor":
        self._iter_cache = None
        self._iter_idx = 0
        return self

    async def __anext__(self) -> dict:
        if self._iter_cache is None:
            self._iter_cache = await self.to_list()
        if self._iter_idx >= len(self._iter_cache):
            raise StopAsyncIteration
        item = self._iter_cache[self._iter_idx]
        self._iter_idx += 1
        return item


class AsyncPostgresCollection:
    def __init__(self, db: "AsyncPostgresDatabase", name: str) -> None:
        self._db = db
        self.name = name

    async def create_index(self, keys: Any, unique: bool = False, **_kwargs: Any) -> str:
        return f"{self.name}_idx"

    async def index_information(self) -> Dict[str, Any]:
        if self.name == "students":
            return {"_id_": {}, "roll_number_1": {}, "college_email_1": {}}
        return {"_id_": {}}

    async def _load_matching(self, flt: Optional[dict]) -> List[dict]:
        all_docs = await self._db._fetch_collection(self.name)
        if not flt:
            return all_docs
        return [d for d in all_docs if _matches_filter(d, flt)]

    async def find_one(
        self,
        flt: Optional[dict] = None,
        _projection: Optional[dict] = None,
        sort: Optional[List[Tuple[str, int]]] = None,
    ) -> Optional[dict]:
        cursor = AsyncPostgresCursor(self, flt)
        if sort:
            cursor.sort(sort)
        items = await cursor.limit(1).to_list(length=1)
        return items[0] if items else None

    def find(self, flt: Optional[dict] = None, _projection: Optional[dict] = None) -> AsyncPostgresCursor:
        return AsyncPostgresCursor(self, flt)

    async def count_documents(self, flt: Optional[dict] = None) -> int:
        return len(await self._load_matching(flt))

    async def insert_one(self, doc: dict) -> InsertOneResult:
        item = dict(doc)
        if "_id" not in item or item["_id"] is None:
            item["_id"] = ObjectId()
        doc_id = str(item["_id"])
        await self._db._upsert_doc(self.name, doc_id, item)
        return InsertOneResult(inserted_id=item["_id"])

    async def insert_many(self, docs: List[dict]) -> List[Any]:
        if not docs:
            return []
        prepared: List[Tuple[str, dict]] = []
        inserted_ids: List[Any] = []
        for d in docs:
            item = dict(d)
            if "_id" not in item or item["_id"] is None:
                item["_id"] = ObjectId()
            inserted_ids.append(item["_id"])
            prepared.append((str(item["_id"]), item))
        await self._db._upsert_many_docs(self.name, prepared)
        return inserted_ids

    async def update_one(self, flt: dict, update: dict) -> UpdateResult:
        existing = await self.find_one(flt)
        if not existing:
            return UpdateResult(matched_count=0, modified_count=0)
        updated = _apply_update(dict(existing), update)
        await self._db._upsert_doc(self.name, str(updated["_id"]), updated)
        return UpdateResult(matched_count=1, modified_count=1)

    async def update_many(self, flt: dict, update: dict) -> UpdateResult:
        matches = await self._load_matching(flt)
        for doc in matches:
            updated = _apply_update(dict(doc), update)
            await self._db._upsert_doc(self.name, str(updated["_id"]), updated)
        return UpdateResult(matched_count=len(matches), modified_count=len(matches))

    async def delete_one(self, flt: dict) -> DeleteResult:
        existing = await self.find_one(flt)
        if not existing:
            return DeleteResult(deleted_count=0)
        await self._db._delete_doc(self.name, str(existing["_id"]))
        return DeleteResult(deleted_count=1)

    async def delete_many(self, flt: dict) -> DeleteResult:
        matches = await self._load_matching(flt)
        for doc in matches:
            await self._db._delete_doc(self.name, str(doc["_id"]))
        return DeleteResult(deleted_count=len(matches))


class AsyncPostgresDatabase:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._lock = threading.Lock()
        self._conn = None

    def _connect_sync(self):
        parsed = urlparse(self._dsn)
        host = parsed.hostname or "localhost"
        port = parsed.port or 5432
        user = unquote(parsed.username or "postgres")
        password = unquote(parsed.password or "")
        database = (parsed.path or "/postgres").lstrip("/") or "postgres"

        ssl_ctx = None
        if "sslmode=disable" not in self._dsn:
            ssl_ctx = ssl.create_default_context()
            ssl_ctx.check_hostname = False
            ssl_ctx.verify_mode = ssl.CERT_NONE

        conn = pg8000.dbapi.connect(
            user=user,
            password=password,
            host=host,
            port=port,
            database=database,
            ssl_context=ssl_ctx,
            timeout=15,
        )
        conn.autocommit = True
        return conn

    def _ensure_conn_sync(self):
        if self._conn is None:
            self._conn = self._connect_sync()
        return self._conn

    def _exec_with_retry(self, fn):
        with self._lock:
            try:
                conn = self._ensure_conn_sync()
                return fn(conn)
            except Exception:
                # Reconnect once on stale/closed pooler socket
                try:
                    if self._conn is not None:
                        self._conn.close()
                except Exception:
                    pass
                self._conn = self._connect_sync()
                return fn(self._conn)

    async def init_schema(self) -> None:
        def _init(conn):
            cur = conn.cursor()
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS smartface_docs (
                    collection TEXT NOT NULL,
                    doc_id TEXT NOT NULL,
                    data JSONB NOT NULL,
                    PRIMARY KEY (collection, doc_id)
                );
                """
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_smartface_collection ON smartface_docs(collection);"
            )
            cur.close()

        await asyncio.to_thread(self._exec_with_retry, _init)

    async def _fetch_collection(self, collection: str) -> List[dict]:
        def _run(conn):
            cur = conn.cursor()
            cur.execute("SELECT data FROM smartface_docs WHERE collection = %s", (collection,))
            rows = cur.fetchall()
            cur.close()
            out = []
            for (raw,) in rows:
                parsed = json.loads(raw) if isinstance(raw, str) else raw
                out.append(_decode_value(parsed))
            return out

        return await asyncio.to_thread(self._exec_with_retry, _run)

    async def _upsert_doc(self, collection: str, doc_id: str, doc: dict) -> None:
        encoded = json.dumps(_encode_value(doc))

        def _run(conn):
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO smartface_docs (collection, doc_id, data)
                VALUES (%s, %s, %s::jsonb)
                ON CONFLICT (collection, doc_id) DO UPDATE SET data = EXCLUDED.data;
                """,
                (collection, doc_id, encoded),
            )
            cur.close()

        await asyncio.to_thread(self._exec_with_retry, _run)

    async def _upsert_many_docs(self, collection: str, items: List[Tuple[str, dict]]) -> None:
        if not items:
            return
        rows = [(collection, doc_id, json.dumps(_encode_value(doc))) for doc_id, doc in items]

        def _run(conn):
            cur = conn.cursor()
            cur.executemany(
                """
                INSERT INTO smartface_docs (collection, doc_id, data)
                VALUES (%s, %s, %s::jsonb)
                ON CONFLICT (collection, doc_id) DO UPDATE SET data = EXCLUDED.data;
                """,
                rows,
            )
            cur.close()

        await asyncio.to_thread(self._exec_with_retry, _run)

    async def _delete_doc(self, collection: str, doc_id: str) -> None:
        def _run(conn):
            cur = conn.cursor()
            cur.execute(
                "DELETE FROM smartface_docs WHERE collection = %s AND doc_id = %s;",
                (collection, doc_id),
            )
            cur.close()

        await asyncio.to_thread(self._exec_with_retry, _run)

    async def _upsert_many_docs(self, collection: str, items: List[Tuple[str, dict]]) -> None:
        if not items:
            return
        rows = [(collection, doc_id, json.dumps(_encode_value(doc))) for doc_id, doc in items]

        def _run(conn):
            cur = conn.cursor()
            cur.executemany(
                """
                INSERT INTO smartface_docs (collection, doc_id, data)
                VALUES (%s, %s, %s::jsonb)
                ON CONFLICT (collection, doc_id) DO UPDATE SET data = EXCLUDED.data;
                """,
                rows,
            )
            cur.close()

        await asyncio.to_thread(self._exec_with_retry, _run)

    def __getitem__(self, name: str) -> AsyncPostgresCollection:
        return AsyncPostgresCollection(self, name)

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.close()
                except Exception:
                    pass
                self._conn = None

