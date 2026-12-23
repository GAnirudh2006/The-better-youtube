# Better YouTube

Explore a fixed archive of YouTube videos by meaning, keywords or a blend of both. Open a video to see related titles. Sign in to keep a watchlist, like videos and personalize recommendations. This independent project searches **549 unique videos**, not YouTube's live catalogue.

## Start on Windows

Use Python 3.13 and double-click **Start Better YouTube.cmd**, then open [the local app](http://127.0.0.1:5055). If the app is already running, open that link directly. Close the server with Ctrl+C. For manual setup from this folder in PowerShell run the following.

```powershell
python -m venv .studio
.\.studio\Scripts\python.exe -m pip install -r requirements.txt
.\.studio\Scripts\python.exe -B app.py
```

On macOS/Linux use `.studio/bin/python`. On first launch the program fetches about 91 MB of verified model files and builds the title matrix. No API token or database server is required for local mode. Later searches work offline. Images and playback require YouTube. Local accounts, cache and the random signing secret live in the private `instance/` directory. Keep it out of version control and shared archives.

### A two-minute tour

1. Search for [people waiting to withdraw money](http://127.0.0.1:5055/search?q=people+waiting+to+withdraw+money&mode=semantic). Compare Keyword, Semantic and Hybrid using the search dropdown. The score is a ranking value, not a probability. Sort or filter by channel.
2. Open [a sample interview](http://127.0.0.1:5055/video?video_id=5RRIQvViQw0). Inspect the related videos and their connection labels. The interface offers a direct YouTube link when embedding fails. Some older uploads are unavailable. In a five-video player spot check two displayed a Play control. No playback guarantee is possible.
3. Create a local account with a unique demo password. Open another title, select Like and Watch later, then inspect For you, History and Liked videos. Clearing history preserves likes and saves. History counts opened pages, including reloads, regardless of playback. It does not measure watch time.

## How it works

- **Corpus** — 550 bundled JSON files. 500 have channel IDs spanning 72 distinct IDs. The full archive has 83 distinct channel display names. The duplicate video ID `-AxZCUrVGBM` is collapsed, preferring a dated record. View counts and dates are historical snapshots.
- **Retrieval** — [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) pretrained ONNX encoder on CPU, pinned revision and SHA-256 checks in `engine.py`. Masked mean pooling, L2 normalization, 128-token limit and 384 features. No fine-tuning. The cached matrix is keyed by corpus and model version. Matrix-vector multiplication yields cosine similarity. NumPy argpartition selects top K, with deterministic ties. English queries work best.
- **Keywords** — IDF-weighted whole words, with title/tag/description/channel weights 4/2/1/3. Hybrid uses 68% cosine and 32% keyword score normalized by the maximum or 1, whichever is larger. Initial thresholds and weights are engineering choices. Filter by channel before retrieving up to 60 results. Sorting applies within the returned candidates.
- **Related videos** — Build up to 16 positive outgoing edges per video using 75% title cosine, 17% tag Jaccard and 8% channel-name match. A direct edge contributes its weight. Each two-hop path adds 0.04 times the product of edge weights. Exclude the current video. Re-rank with 0.24 times cosine to the user's weighted profile. Each item's profile weight is min(4, log(1 + opens)) plus 1.5 for a like and 0.75 for a save. For you uses this profile across unopened videos. There is no claim of improved real engagement.
- **Scale** — Graph construction is quadratic, appropriate for this small archive. Rebuild by restarting after changing metadata. For a much larger corpus use incremental indexing and approximate nearest neighbors. Archive popularity and same-channel links can bias suggestions.

## Two verified storage configurations

The default `BACKEND=local` reads JSON, traverses weighted edges in memory and stores accounts and activity in SQLite. The Flask application runs with Waitress on loopback. Passwords use Werkzeug hashes. State-changing forms use session-bound CSRF tokens.

For **polyglot mode**, provision separate empty databases with credentials you control. Use a MySQL 8.4 database named `better_video` with table create/read/write privileges, a MongoDB database with read/write privileges and Neo4j 5.26 or newer with schema and graph write permissions. Use an isolated instance for tests. Copy `.env.example` to `.env`, set `BACKEND=polyglot` and fill in the listed credentials. Restart the same entrypoint. No legacy import scripts are required.

- MySQL persists `by_accounts` and `by_activity`. Existing legacy accounts are not migrated.
- MongoDB upserts the bundled metadata by video ID into `by_videos`, then supplies ordered documents for indexing. Use a dedicated database because matching IDs are updated.
- Neo4j merges `BYVideo` nodes and versioned `BY_RELATED` relationships. Parameterized Cypher generates one-hop and two-hop candidates. Older graph versions are retained. MySQL feedback personalizes the results in Python.
- Check [health](http://127.0.0.1:5055/health) for the active mode. The full mode fails on missing dependencies or configuration instead of silently switching. The two modes do not share accounts. Tests create random test users when polyglot mode is enabled.

## Evaluation

```powershell
.\.studio\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.studio\Scripts\python.exe -B -m pytest tests -q
.\.studio\Scripts\python.exe -B evaluate.py
.\.studio\Scripts\python.exe -B browser_check.py
```

Browser checks use installed Google Chrome, a temporary account database and a stubbed external player. To test polyglot mode run pytest again with the separate test databases configured. [Local tests](reports/local.txt) · [Polyglot tests](reports/polyglot.txt) · [Browser checks](reports/browser.txt) · [Real embed spot checks](reports/embed_check.txt).

The following is a diagnostic over [24 hand-written known-item queries](queries.tsv) created after seeing target titles. Each has a single expected ID. Alternative relevant videos receive no credit. This is not an independent evaluation, user study or measured improvement in click-through rate. [Raw IDs, ranks and timings](reports/retrieval.json). The original prefix algorithm was reproduced on the same deduplicated corpus with stable ID order.

| Ranker | Hit@1 | Hit@5 | Hit@10 | MRR@10 |
|---|---:|---:|---:|---:|
| Original prefix | 13/24 | 17/24 | 18/24 | 0.6302 |
| Keyword | 15/24 | 21/24 | 22/24 | 0.7378 |
| MiniLM | 18/24 | 23/24 | 23/24 | 0.8403 |
| Hybrid | 20/24 | 22/24 | 22/24 | 0.8750 |

Hybrid ranked more targets first. Semantic alone recovered one more target in the top ten. Further validation needs independently written queries, multiple relevance judgments and interaction data.

## API and release notes

Try `GET /api/search?q=bank&mode=hybrid&k=5`. Modes are keyword, semantic and hybrid. Optional parameters are channel, sort (relevance, views, published) and k (1–60). `GET /health` reports initialized index metadata.

This is a local portfolio application. No deployment or external writes are required. Before public hosting, verify the original code and metadata redistribution rights, review YouTube's terms, protect credentials with a secret manager, enable TLS and HTTPS_ONLY=1, add rate limits and provide an account deletion and retention policy. Do not expose test database ports. YouTube embeds, views, titles and thumbnails belong to their respective providers and owners.
