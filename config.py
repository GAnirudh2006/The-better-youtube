import os

from dotenv import load_dotenv

load_dotenv()

mysql_host = os.getenv("MYSQL_HOST", "localhost")
mysql_user = os.getenv("MYSQL_USER", "root")
mysql_pass = os.getenv("MYSQL_PASSWORD", "")
mysql_name = os.getenv("MYSQL_DATABASE", "VIDEOS")

neo4j_uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
neo4j_user = os.getenv("NEO4J_USER", "neo4j")
neo4j_pass = os.getenv("NEO4J_PASSWORD", "")
neo4j_name = os.getenv("NEO4J_NAME", "video_search_engine")

flask_secret_key = os.getenv("FLASK_SECRET_KEY") or os.urandom(32)