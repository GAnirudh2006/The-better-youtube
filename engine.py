"""Local title embeddings, lexical retrieval and a sparse content graph."""

import hashlib, json, os, re, unicodedata, urllib.request, tempfile
from pathlib import Path
from functools import lru_cache
from collections import Counter
import numpy as np
from tokenizers import Tokenizer
import onnxruntime as ort

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "instance"
REV = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
FILES = {
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "onnx/model.onnx": "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452",
}


def assets():
    CACHE.mkdir(exist_ok=True)
    for name, digest in FILES.items():
        file = CACHE / Path(name).name
        if not file.exists():
            print("Downloading", name, flush=True)
            with urllib.request.urlopen(
                f"https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/{REV}/{name}",
                timeout=120,
            ) as response:
                data = response.read(100000000)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("Model download integrity check failed")
            with tempfile.NamedTemporaryFile(dir=CACHE, delete=False) as f:
                f.write(data)
            os.replace(f.name, file)
        if hashlib.sha256(file.read_bytes()).hexdigest() != digest:
            raise ValueError(
                f"Unexpected checksum for {file}. Move it aside and retry."
            )


def catalog():
    rows = {}
    for file in sorted((ROOT / "data/test").glob("*.json")):
        d = json.loads(file.read_text(encoding="utf8"))["videoInfo"]
        s = d["snippet"]
        i = d["id"]
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", i):
            raise ValueError(file.name)
        if i in rows and rows[i]["published"]:
            continue
        rows[i] = dict(
            id=i,
            title=s["title"].strip(),
            channel=s["channelTitle"].strip(),
            published=s.get("publishedAt", "")[:10],
            tags=s.get("tags", []) or [],
            description=s["description"],
            views=int(d["statistics"].get("viewCount") or 0),
        )
    return [rows[k] for k in sorted(rows)]


def words(s):
    return re.findall(
        r"\w+",
        "".join(
            c
            for c in unicodedata.normalize("NFKD", s.casefold())
            if not unicodedata.combining(c)
        ),
    )


def top(scores, k):
    k = min(len(scores), max(0, k))
    if not k:
        return []
    a = np.argpartition(-scores, k - 1)[:k]
    # Include cutoff ties before breaking them by canonical ID order.
    a = np.flatnonzero(scores >= scores[a].min())
    return a[np.lexsort((a, -scores[a]))][:k].tolist()


class Encoder:
    def __init__(self):
        assets()
        self.tokenizer = Tokenizer.from_file(str(CACHE / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=128)
        self.tokenizer.enable_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 3
        self.model = ort.InferenceSession(
            str(CACHE / "model.onnx"), options, providers=["CPUExecutionProvider"]
        )

    def encode(self, texts):
        batches = []
        for start in range(0, len(texts), 24):
            items = self.tokenizer.encode_batch(texts[start : start + 24])
            feed = {
                k: np.array([getattr(t, field) for t in items], dtype=np.int64)
                for k, field in [
                    ("input_ids", "ids"),
                    ("token_type_ids", "type_ids"),
                    ("attention_mask", "attention_mask"),
                ]
            }
            h = self.model.run(None, feed)[0]
            mask = feed["attention_mask"][:, :, None].astype("float32")
            mean = (h * mask).sum(1) / mask.sum(1)
            batches.append(
                mean / np.maximum(np.linalg.norm(mean, axis=1, keepdims=True), 1e-9)
            )
        return np.vstack(batches)


class Index:
    def __init__(self, rows):
        self.rows = rows
        self.pos = {r["id"]: i for i, r in enumerate(rows)}
        self.version = hashlib.sha256(
            (REV + "v1" + json.dumps(rows, sort_keys=True)).encode()
        ).hexdigest()
        self.encoder = Encoder()
        path = CACHE / (self.version + ".npy")
        if not path.exists():
            embeddings = self.encoder.encode([v["title"] for v in rows])
            with tempfile.NamedTemporaryFile(dir=CACHE, delete=False) as f:
                np.save(f, embeddings)
            os.replace(f.name, path)
        self.vec = np.load(path, allow_pickle=False)
        if self.vec.shape != (len(rows), 384) or not np.isfinite(self.vec).all():
            raise ValueError("Invalid index")
        self.fields = [
            tuple(
                set(words(t))
                for t in [
                    v["title"],
                    " ".join(v["tags"]),
                    v["description"],
                    v["channel"],
                ]
            )
            for v in rows
        ]
        self.postings = {}
        for i, fields in enumerate(self.fields):
            for terms, w in zip(fields, (4, 2, 1, 3)):
                for term in terms:
                    post = self.postings.setdefault(term, {})
                    post[i] = post.get(i, 0) + w
        self.edges = {}
        cos = self.vec @ self.vec.T
        tags = [set(t.casefold().strip() for t in r["tags"] if t.strip()) for r in rows]
        for i, r in enumerate(rows):
            other = np.array(
                [
                    0.17 * len(tags[i] & tags[j]) / max(1, len(tags[i] | tags[j]))
                    + 0.08 * (r["channel"] == s["channel"])
                    for j, s in enumerate(rows)
                ]
            )
            score = 0.75 * cos[i] + other
            score[i] = -1
            self.edges[r["id"]] = {
                rows[j]["id"]: round(float(score[j]), 6)
                for j in top(score, 16)
                if score[j] > 0
            }

    def lexical(self, q):
        scores = np.zeros(len(self.rows))
        for term in set(words(q)):
            post = self.postings.get(term, {})
            idf = np.log((len(scores) + 1) / (len(post) + 1)) + 1
            for i, w in post.items():
                scores[i] += idf * w
        return scores

    @lru_cache(maxsize=256)
    def query(self, q):
        return self.vec @ self.encoder.encode([q])[0]

    def search(self, q, mode="hybrid", channel="", sort="relevance", k=60):
        if not words(q):
            return []
        lexical = self.lexical(q)
        if mode == "keyword":
            scores = lexical
        elif mode == "semantic":
            scores = self.query(q)
        else:
            scores = 0.68 * self.query(q) + 0.32 * lexical / max(lexical.max(), 1)
        valid = np.array([not channel or v["channel"] == channel for v in self.rows])
        valid &= scores > (
            0 if mode == "keyword" else 0.15 if mode == "semantic" else 0.10
        )
        candidates = np.flatnonzero(valid)
        order = [int(candidates[j]) for j in top(scores[candidates], k)]
        if sort in ("views", "published"):
            order.sort(key=lambda i: self.rows[i][sort], reverse=True)
        return [dict(self.rows[i], score=round(float(scores[i]), 4)) for i in order]

    def walk(self, source):
        hits = Counter(self.edges[source])
        for mid, w in self.edges[source].items():
            for end, v in self.edges[mid].items():
                if end != source:
                    hits[end] += 0.04 * w * v
        return hits

    def recommend(self, history, source=None, walk=None, k=12):
        walk = walk or self.walk
        active = [
            (
                self.pos[h["video"]],
                min(4, np.log1p(h["clicks"])) + 1.5 * h["liked"] + 0.75 * h["saved"],
            )
            for h in history
            if h["video"] in self.pos
        ]
        profile = np.zeros(len(self.rows))
        if active:
            ids, weights = zip(*active)
            p = np.average(self.vec[list(ids)], axis=0, weights=weights)
            profile = self.vec @ p / max(1e-8, np.linalg.norm(p))
        candidates = walk(source) if source else {r["id"]: 0.0 for r in self.rows}
        seen = {h["video"] for h in history if h["clicks"]}
        scored = [
            (v, float(w + 0.24 * profile[self.pos[v]]))
            for v, w in candidates.items()
            if v != source and (source or v not in seen)
        ]
        return [
            self.rows[self.pos[v]]
            for v, _ in sorted(scored, key=lambda x: (-x[1], x[0]))[:k]
        ]


if __name__ == "__main__":
    index = Index(catalog())
    print(
        "Videos",
        len(index.rows),
        "shape",
        index.vec.shape,
        "graph edges",
        sum(map(len, index.edges.values())),
    )
    print([r["title"] for r in index.search("cash shortage at banks")[:3]])
