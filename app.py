import os, secrets, re, hmac
from urllib.parse import urlencode
from flask import (
    Flask,
    render_template,
    session,
    request,
    redirect,
    url_for,
    flash,
    abort,
    jsonify,
)
from storage import Store, Layer
from engine import CACHE, words


def create_app(store=None, layer=None):
    app = Flask(__name__)
    db = store or Store()
    layer = layer or Layer(db.full)
    idx = layer.index
    library = {x["id"]: x for x in idx.rows}
    channels = sorted({v["channel"] for v in idx.rows}, key=str.casefold)
    secret = os.getenv("FLASK_SECRET_KEY")
    if not secret:
        f = CACHE / "session.key"
        if not f.exists():
            with f.open("xb") as out:
                out.write(secrets.token_bytes(32))
        secret = f.read_bytes()
    app.config.update(
        SECRET_KEY=secret,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("HTTPS_ONLY") == "1",
        MAX_CONTENT_LENGTH=16384,
    )

    @app.before_request
    def protect():
        if request.method == "POST":
            token = request.form.get("csrf", "")
            if (
                not token.isascii()
                or not hmac.compare_digest(token, session.get("csrf", "missing"))
                or "csrf" not in session
            ):
                abort(400)
        session.setdefault("csrf", secrets.token_hex(24))

    @app.after_request
    def headers(response):
        response.headers.update(
            {
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "strict-origin-when-cross-origin",
                "Content-Security-Policy": "default-src 'self'; img-src 'self' https://i.ytimg.com; frame-src https://www.youtube-nocookie.com; object-src 'none'; base-uri 'none'; form-action 'self'",
            }
        )
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.template_filter("compact")
    def compact(n):
        return (
            f"{n / 1e6:.1f}M"
            if n >= 1e6
            else f"{n / 1000:.1f}K"
            if n >= 1000
            else str(n)
        )

    @app.context_processor
    def context():
        return dict(
            total=len(library),
            channels=channels,
            username=session.get("user"),
            csrf=session["csrf"],
            backend="Polyglot" if db.full else "Local",
        )

    @app.route("/login", methods=["GET", "POST"])
    @app.route("/register", methods=["GET", "POST"])
    def account():
        register = request.path == "/register"
        if request.method == "POST":
            user = request.form.get("username", "").strip().lower()
            password = request.form.get("password", "")
            if (
                not re.fullmatch("[a-z0-9_]{3,32}", user)
                or not 8 <= len(password) <= 128
            ):
                flash(
                    "Use 3–32 letters, digits or underscores and an 8–128 character password."
                )
            elif (db.register if register else db.login)(user, password):
                session.clear()
                session["user"] = user
                return redirect("/")
            else:
                flash(
                    "Username already taken."
                    if register
                    else "Check your username and password."
                )
        return render_template("hub.html", page="account", register=register)

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect("/")

    @app.post("/activity/<action>")
    def update(action):
        user = session.get("user")
        if not user:
            return redirect("/login")
        vid = request.form.get("id")
        if action not in ("clear", "saved", "liked", "open") or (
            action != "clear" and vid not in library
        ):
            abort(400)
        db.update(user, vid, action)
        if action == "clear":
            return redirect("/library/history")
        if action == "open":
            return "", 204
        return redirect(url_for("video", video_id=vid))

    def params():
        q = request.values.get("q", request.values.get("search_query", "")).strip()
        mode = request.values.get("mode", "hybrid")
        channel = request.values.get("channel", "")
        sort = request.values.get("sort", "relevance")
        if (
            len(q) > 160
            or mode not in ("hybrid", "keyword", "semantic")
            or sort not in ("relevance", "views", "published")
            or (channel and channel not in channels)
        ):
            abort(400)
        return q, mode, channel, sort

    @app.get("/api/search")
    def api():
        q, m, c, s = params()
        k = request.args.get("k", 10, type=int)
        if not 1 <= k <= 60 or not words(q):
            abort(400)
        return jsonify(mode=m, results=idx.search(q, m, c, s, k))

    @app.get("/health")
    def health():
        return jsonify(
            videos=len(library),
            dimensions=idx.vec.shape[1],
            backend="polyglot" if db.full else "local",
            version=idx.version,
        )

    @app.get("/")
    @app.route("/search", methods=["GET", "POST"])
    @app.get("/library/<section>")
    def home(section=None):
        q, m, c, s = params()
        page = "home"
        heading = "Discover"
        history = db.history(session.get("user"))
        if section:
            if section not in ("saved", "liked", "history", "personal"):
                abort(404)
            if "user" not in session:
                return redirect("/login")
            page = section
            heading = dict(
                saved="Watch later",
                liked="Liked videos",
                history="Recently opened",
                personal="For you",
            )[section]
            if section == "personal":
                rows = idx.recommend(history, k=60) if history else []
            else:
                rows = [
                    library[h["video"]]
                    for h in history
                    if h["video"] in library
                    and h["clicks" if section == "history" else section]
                ]
        elif request.path == "/search":
            page = "search"
            heading = "Search results" if not q else f"“{q}”"
            if q:
                rows = idx.search(q, m, c, s)
            elif c:
                rows = sorted(
                    [r for r in idx.rows if r["channel"] == c],
                    key=lambda r: r["published" if s == "published" else "views"],
                    reverse=True,
                )
            else:
                rows = []
        else:
            groups = {}
            for r in sorted(idx.rows, key=lambda r: -r["views"]):
                groups.setdefault(r["channel"], []).append(r)
            rows = [
                g[i]
                for i in range(max(map(len, groups.values())))
                for g in groups.values()
                if i < len(g)
            ]
        n = max(1, request.args.get("p", 1, type=int))

        def link(p):
            return (
                url_for("home", section=section, p=p)
                if section
                else (
                    "/?p=" + str(p)
                    if page == "home"
                    else "/search?"
                    + urlencode(dict(q=q, mode=m, channel=c, sort=s, p=p))
                )
            )

        return render_template(
            "hub.html",
            page=page,
            heading=heading,
            rows=rows[(n - 1) * 12 : n * 12],
            q=q,
            mode=m,
            channel=c,
            sort=s,
            count=len(rows),
            prev=link(n - 1) if n > 1 else None,
            nxt=link(n + 1) if n * 12 < len(rows) else None,
            n=n,
        )

    @app.get("/video")
    def video():
        vid = request.args.get("video_id")
        if vid not in library:
            abort(404)
        history = db.history(session.get("user"))
        state = next((r for r in history if r["video"] == vid), {})
        items = idx.recommend(history, vid, layer.walk)
        for i, r in enumerate(items):
            common = set(t.lower() for t in r["tags"]) & set(
                t.lower() for t in library[vid]["tags"]
            )
            reason = (
                "Same channel"
                if r["channel"] == library[vid]["channel"]
                else (
                    "Shared tag · " + sorted(common)[0][:35]
                    if common
                    else (
                        "Similar title"
                        if r["id"] in idx.edges[vid]
                        else "Related through another video"
                    )
                )
            )
            items[i] = dict(r, reason=reason)
        return render_template(
            "hub.html", page="video", v=library[vid], state=state, rows=items
        )

    return app


if __name__ == "__main__":
    from waitress import serve

    app = create_app()
    host = os.getenv("BIND_HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "5055"))
    print(f"Better YouTube listening at http://{host}:{port}", flush=True)
    serve(app, host=host, port=port, threads=6)
