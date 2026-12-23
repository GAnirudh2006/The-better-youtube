from flask import Flask, render_template
import config
from mongodb import MongoDB, generate_embedding
import numpy as np
import re
import unicodedata
from flask import request,redirect,session
from mysql import verify_user,create_user, clicked
from neo import User, get_ordered_related_videos

embedding_url = "https://api-inference.huggingface.co/pipeline/feature-extraction/sentence-transformers/all-MiniLM-L6-v2"

app = Flask(__name__)
app.secret_key = config.flask_secret_key
mongo = MongoDB()
db = mongo.db
VIDEO_RESULT_LIMIT = 30


def get_top_k(scores: np.ndarray, k: int) -> np.ndarray:
    idx = np.argpartition(scores, -k)[-k:]
    return idx[np.argsort(scores[idx])][::-1]


def _search_terms(text: str) -> set[str]:
    normalized = unicodedata.normalize("NFKD", text.casefold())
    without_accents = "".join(char for char in normalized if not unicodedata.combining(char))
    return set(re.findall(r"\w+", without_accents))


def _matches_term(query_term: str, content_terms: set[str]) -> bool:
    return any(term.startswith(query_term) for term in content_terms)


def rank(videos: list[dict], query: str, k: int) -> list[dict]:
    query_terms = _search_terms(query)
    if not query_terms or k <= 0:
        return []

    scored_videos = []
    for video in videos:
        snippet = video.get("videoInfo", {}).get("snippet", {})
        title_terms = _search_terms(snippet.get("title", ""))
        description_terms = _search_terms(snippet.get("description", ""))
        tags = snippet.get("tags", [])
        tag_terms = _search_terms(" ".join(tag for tag in tags if isinstance(tag, str)))
        score = (
            4 * sum(_matches_term(term, title_terms) for term in query_terms)
            + 2 * sum(_matches_term(term, tag_terms) for term in query_terms)
            + sum(_matches_term(term, description_terms) for term in query_terms)
        )
        if score:
            scored_videos.append((score, video))

    scored_videos.sort(key=lambda result: result[0], reverse=True)
    return [video for _, video in scored_videos[:k]]

def rank_with_(embeddings, query: str, k: int, hf_token: str) -> list[str]:
    if k > len(embeddings):
        raise ValueError("k must be less than the number of videos")
    video_ids = [curr_dict["_id"] for curr_dict in embeddings]

    # Separate the embeddings and video IDs
    video_ids, embeddings = zip(*[(video['_id'], video['title_embedding_hf']) for video in embeddings])
    embeddings = [np.array(i).reshape(1, -1) for i in embeddings]

    query_embedding = generate_embedding(query, hf_token)
    embeddings = np.concatenate(embeddings, axis=0)
    # print(embeddings.shape)
    dots = np.dot(query_embedding, embeddings.T)
    emb_norm = np.linalg.norm(embeddings, axis=1).reshape(1, -1)
    query_norm = np.linalg.norm(query_embedding)
    scores = np.divide(dots, (emb_norm * query_norm)).reshape(-1)
    top_k_idx = get_top_k(scores, k)
    list_ix=[video_ids[i] for i in top_k_idx]
    query = {"_id": {"$in": list_ix}}
    # Return the top k video IDs instead of the indices
    return list(db.test.find(query))

@app.route('/')
def default():
    if 'username' in session:
        videos = list(db.test.find().sort('_id', -1).limit(VIDEO_RESULT_LIMIT))
        search_results = list(zip(videos, range(1, len(videos) + 1)))
        return render_template('index.html', search_results=search_results, search_query='')
    return render_template("login.html")

@app.route('/login', methods = ['POST', 'GET'])
def login():
    user = ""
    trending = []
    subscriptions = []
    recommended = []
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        valid = verify_user(username,password)
        if valid != 1:
             return redirect("/")
        else:
            session['username'] = username
            return redirect("/")
    else:
        return render_template('login.html', result = [])

@app.route('/register', methods = ['POST', 'GET'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        valid = create_user(username,password)
        if valid == 0 or valid == 5:
            return render_template('/index.html')
        if valid == 10:
            session['username'] = username
            user= User(username)
            user.register()
            return redirect("/")

@app.route('/search', methods=['POST'])
def search():
    if request.method == 'POST':
        search_query = request.form['search_query']

        # Call your MongoDB search function
        videos = list(db.test.find())
        results = rank(videos, search_query, VIDEO_RESULT_LIMIT)
        results=list(zip(results,range(1,len(results)+1)))
        return render_template('index.html', search_results=results, search_query=search_query)


@app.route('/video')
def video_page():
    # Fetch video details based on the video_id
    # This is where you would retrieve information about the selected video
    # For example, you might fetch details from a database or an API
    video_id=request.args.get('video_id')
    print(request.args.get('search_query'),request.args.get('rank'))
    clicked(session['username'],video_id,request.args.get('search_query'),request.args.get('rank'))
    video_details = get_video_details(video_id)
    print(video_id)
    similar_list = get_ordered_related_videos(session['username'],video_id)
    query = {"videoInfo.id": {"$in": similar_list}}
    similar_list = list(db.test.find(query))
    similar_list=list(zip(similar_list,range(1,len(similar_list)+1)))

    # Render the video page template with the video details
    return render_template('index.html', video_details=video_details, search_results=similar_list)

def get_video_details(video_id):
    video_details = db.test.find_one({ "videoInfo.id": video_id })

    if video_details:
        # Increment the view count
        db.test.update_one(
            {"videoInfo.id": video_id},
            {"$inc": {"videoInfo.statistics.viewCount": 1}}
        )

    return video_details



if __name__=="__main__":
    app.run(debug=True)
