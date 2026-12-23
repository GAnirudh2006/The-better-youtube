"""Known-item diagnostics. The queries were written after seeing target titles."""

from engine import Index, catalog, ROOT, words
import json, statistics, time, collections


def original(idx, q):
    terms = set(words(q))
    scored = []
    for r, fields in zip(idx.rows, idx.fields):
        score = sum(
            w * sum(any(t.startswith(term) for t in vocab) for term in terms)
            for w, vocab in zip((4, 2, 1), fields)
        )
        if score:
            scored.append((score, r["id"]))
    return [i for s, i in sorted(scored, key=lambda pair: -pair[0])[:10]]


def evaluate():
    src = [
        json.loads(p.read_text(encoding="utf8"))["videoInfo"]
        for p in sorted((ROOT / "data/test").glob("*.json"))
    ]
    channels = [v["snippet"]["channelId"] for v in src if "channelId" in v["snippet"]]
    idx = Index(catalog())
    report = dict(
        records=len(src),
        unique=len(idx.rows),
        duplicates=[
            i for i, n in collections.Counter(v["id"] for v in src).items() if n > 1
        ],
        with_channel_id=len(channels),
        channel_ids=len(set(channels)),
        channel_names=len(set(v["channel"] for v in idx.rows)),
        version=idx.version,
        edges=sum(map(len, idx.edges.values())),
        modes={},
    )
    cases = [
        line.split("\t")
        for line in (ROOT / "queries.tsv").read_text(encoding="utf-8-sig").splitlines()
    ]
    print(report)
    for mode in ["original", "keyword", "semantic", "hybrid"]:
        trials = []
        for target, q in cases:
            assert target in idx.pos
            idx.query.cache_clear()
            start = time.perf_counter()
            hits = (
                original(idx, q)
                if mode == "original"
                else [v["id"] for v in idx.search(q, mode, k=10)]
            )
            trials.append(
                dict(
                    query=q,
                    target=target,
                    ids=hits,
                    rank=hits.index(target) + 1 if target in hits else None,
                    ms=round((time.perf_counter() - start) * 1000, 4),
                )
            )
        n = len(cases)
        result = dict(
            n=n,
            hits1=sum(t["rank"] == 1 for t in trials),
            hits5=sum((t["rank"] or 11) <= 5 for t in trials),
            hits10=sum(bool(t["rank"]) for t in trials),
            MRR10=round(sum(1 / t["rank"] for t in trials if t["rank"]) / n, 4),
            median_ms=round(statistics.median(t["ms"] for t in trials), 3),
        )
        print(mode, result)
        report["modes"][mode] = dict(**result, trials=trials)
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports/retrieval.json").write_text(
        json.dumps(report, indent=2), encoding="utf8"
    )


if __name__ == "__main__":
    evaluate()
