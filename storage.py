"""SQLite for a single-machine demo, MySQL + MongoDB + Neo4j for the full stack."""

import os, sqlite3, time
from contextlib import contextmanager
from werkzeug.security import generate_password_hash, check_password_hash
from engine import CACHE, Index, catalog
from dotenv import load_dotenv

load_dotenv()


class Store:
    def __init__(self, path=None):
        CACHE.mkdir(exist_ok=True)
        self.full = path is None and os.getenv("BACKEND", "local") == "polyglot"
        self.path = path or CACHE / "library.sqlite"
        if self.full:
            import pymysql

            self.args = dict(
                host=os.environ["MYSQL_HOST"],
                port=int(os.getenv("MYSQL_PORT", 3306)),
                user=os.environ["MYSQL_USER"],
                password=os.environ["MYSQL_PASSWORD"],
                database=os.environ["MYSQL_DATABASE"],
                charset="utf8mb4",
                connect_timeout=5,
                cursorclass=pymysql.cursors.DictCursor,
            )
            self.integrity = pymysql.IntegrityError
        else:
            self.integrity = sqlite3.IntegrityError
        with self.cursor() as run:
            run(
                "CREATE TABLE IF NOT EXISTS by_accounts (username VARCHAR(40) PRIMARY KEY, digest VARCHAR(256) NOT NULL)"
            )
            run(
                "CREATE TABLE IF NOT EXISTS by_activity (username VARCHAR(40),video VARCHAR(11), clicks INTEGER DEFAULT 0, saved INTEGER DEFAULT 0, liked INTEGER DEFAULT 0, opened BIGINT DEFAULT 0, PRIMARY KEY(username,video))"
                + (" CHARACTER SET utf8mb4 COLLATE utf8mb4_bin" if self.full else "")
            )

    @contextmanager
    def cursor(self):
        if self.full:
            import pymysql

            db = pymysql.connect(**self.args)
        else:
            db = sqlite3.connect(self.path, timeout=10)
            db.row_factory = sqlite3.Row
        try:
            cur = db.cursor()

            def run(query, args=()):
                cur.execute(query.replace("?", "%s") if self.full else query, args)
                return cur

            yield run
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def register(self, user, password):
        try:
            with self.cursor() as run:
                run(
                    "INSERT INTO by_accounts VALUES (?,?)",
                    (user, generate_password_hash(password)),
                )
        except self.integrity:
            return False
        return True

    def login(self, user, password):
        with self.cursor() as run:
            r = run(
                "SELECT digest FROM by_accounts WHERE username=?", (user,)
            ).fetchone()
        return bool(r and check_password_hash(r["digest"], password))

    def history(self, user):
        if not user:
            return []
        with self.cursor() as run:
            return [
                dict(r)
                for r in run(
                    "SELECT * FROM by_activity WHERE username=? AND (clicks>0 OR saved>0 OR liked>0) ORDER BY opened DESC,video",
                    (user,),
                ).fetchall()
            ]

    def update(self, user, vid, action):
        with self.cursor() as run:
            if action == "clear":
                run(
                    "UPDATE by_activity SET clicks=0,opened=0 WHERE username=?", (user,)
                )
                return
            if action not in ("open", "saved", "liked"):
                raise ValueError("unknown action")
            run(
                ("INSERT IGNORE" if self.full else "INSERT OR IGNORE")
                + " INTO by_activity(username,video) VALUES(?,?)",
                (user, vid),
            )
            if action == "open":
                run(
                    "UPDATE by_activity SET clicks=clicks+1,opened=? WHERE username=? AND video=?",
                    (time.time_ns(), user, vid),
                )
            else:
                run(
                    f"UPDATE by_activity SET {action}=1-{action} WHERE username=? AND video=?",
                    (user, vid),
                )


class Layer:
    def __init__(self, full=False):
        rows = catalog()
        if full:
            from pymongo import MongoClient, ReplaceOne
            from neo4j import GraphDatabase

            self.mongo = MongoClient(
                os.environ["MONGO_URI"], serverSelectionTimeoutMS=5000
            )
            col = self.mongo[os.getenv("MONGO_DATABASE", "better_video")].by_videos
            col.bulk_write(
                [
                    ReplaceOne({"_id": r["id"]}, dict(_id=r["id"], **r), upsert=True)
                    for r in rows
                ]
            )
            rows = list(
                col.find({"_id": {"$in": [r["id"] for r in rows]}}, {"_id": 0}).sort(
                    "_id"
                )
            )
            self.graph = GraphDatabase.driver(
                os.environ["NEO4J_URI"],
                auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]),
            )
            self.db = os.getenv("NEO4J_NAME", "neo4j")
        self.index = Index(rows)
        if full:
            self.cypher(
                "CREATE CONSTRAINT by_id IF NOT EXISTS FOR (n:BYVideo) REQUIRE n.id IS UNIQUE"
            )
            self.cypher(
                "UNWIND $ids AS id MERGE (:BYVideo {id:id})", ids=list(self.index.pos)
            )
            links = [
                dict(a=a, b=b, w=w)
                for a, hits in self.index.edges.items()
                for b, w in hits.items()
            ]
            self.cypher(
                """UNWIND $links AS link MATCH (a:BYVideo {id:link.a}), (b:BYVideo {id:link.b})
   MERGE (a)-[r:BY_RELATED {version:$version}]->(b) SET r.weight=link.w""",
                links=links,
                version=self.index.version,
            )

    def cypher(self, query, **params):
        with self.graph.session(database=self.db) as session:
            return session.run(query, params).data()

    def walk(self, source):
        if not hasattr(self, "graph"):
            return self.index.walk(source)
        records = self.cypher(
            """CALL () {
   MATCH (s:BYVideo {id:$source})-[a:BY_RELATED {version:$version}]->(v)
   RETURN v.id AS id,a.weight AS w
   UNION ALL
   MATCH (s:BYVideo {id:$source})-[a:BY_RELATED {version:$version}]->(m)-[b:BY_RELATED {version:$version}]->(v)
   WHERE v<>s RETURN v.id AS id,.04*a.weight*b.weight AS w
   }
   RETURN id,sum(w) AS score""",
            source=source,
            version=self.index.version,
        )
        return {r["id"]: r["score"] for r in records}
