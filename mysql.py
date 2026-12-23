import pymysql
from datetime import datetime
import config
# from neo import User

connection = pymysql.connect(
    host=config.mysql_host,
    user=config.mysql_user,
    password=config.mysql_pass,
    db=config.mysql_name,
    charset='utf8mb4',
    cursorclass=pymysql.cursors.DictCursor,
)

def _ensure_connection():
	if not connection.open:
		connection.connect()
	else:
		connection.ping(reconnect=True)

def verify_user(username,password):
	_ensure_connection()
	c = connection.cursor()
	sql = "SELECT `username`, `password` FROM `users` WHERE `username`=%s"
	c.execute(sql, (username,))
	L = list(c);
	if len(L) > 0:
		if L[0]['password'] == password:
			return 1
		else:
			return 0
	else:
		return 2

def create_user(username,password):
	valid = verify_user(username,password)
	if valid == 0:
		return 0
	if valid == 2:
		c = connection.cursor()
		sql = "INSERT INTO `users` (`username`, `password`) VALUES (%s,%s)"
		c.execute(sql, (username,password))
		connection.commit()
		return 10



def clicked(user_id, video_id, search_query, video_rank):
    if connection.open:
        cursor = connection.cursor()
    else:
        # Reopen the connection if it's closed
        connection.connect()
        cursor = connection.cursor()
    
    # Create the 'clicks' table if it doesn't exist
    cursor.execute("CREATE TABLE IF NOT EXISTS clicks (user_id VARCHAR(255), video_id VARCHAR(255), search_query VARCHAR(255), video_rank INT, click_timestamp DATETIME, clicks INT);")
    
    # Check if there are existing clicks for this user, video, and search query
    cursor.execute("SELECT clicks FROM clicks WHERE user_id = '{}' AND video_id = '{}' AND search_query = '{}';".format(user_id, video_id, search_query))
    results = cursor.fetchall()

    if len(results) == 0:
        # If no clicks exist, insert a new record
        query = "INSERT INTO clicks(user_id, video_id, search_query, video_rank, click_timestamp, clicks) VALUES ('{}', '{}', '{}', {}, '{}', {});".format(user_id, video_id, search_query, video_rank, datetime.now(), 1)
        print(user_id, video_id, search_query, video_rank, datetime.now(), 1)
        cursor.execute(query)
    else:
        # If clicks exist, update the clicks count
        query = "UPDATE clicks SET clicks = clicks + 1 WHERE user_id = '{}' AND video_id = '{}' AND search_query = '{}';".format(user_id, video_id, search_query)
        cursor.execute(query)

    connection.commit()
    connection.close()

def refresh_trending_videos():
    # For simplicity, let's assume trending videos are the ones with the highest click counts for now
    db = pymysql.connect(
        host=config.mysql_host,
        user=config.mysql_user,
        password=config.mysql_pass,
        db=config.mysql_name,
        charset='utf8mb4',
        cursorclass=pymysql.cursors.Cursor,
    )
    cursor = db.cursor()

    # Query to get trending videos (assuming higher clicks mean trending)
    query = "SELECT video_id, SUM(clicks) AS total_clicks FROM clicks GROUP BY video_id ORDER BY total_clicks DESC LIMIT 10;"
    cursor.execute(query)

    trending_videos = cursor.fetchall()
    db.close()

    return trending_videos

def get_trending_videos():
    # Call the refresh_trending_videos function to ensure the trending videos are up-to-date
    trending_videos = refresh_trending_videos()

    return trending_videos

def get_clicks(user_id, video_id):
    if connection.open:
        cursor = connection.cursor()
    else:
        # Reopen the connection if it's closed
        connection.connect()
        cursor = connection.cursor()
    cursor.execute("SELECT  SUM(clicks) FROM clicks WHERE user_id = '{}' AND video_id = '{}';".format(user_id, video_id))
    print(video_id)
    print("SELECT  SUM(clicks) FROM clicks WHERE user_id = '{}' AND video_id = '{}';".format(user_id, video_id))
    results = cursor.fetchall()
    print(results)
    if len(results) == 0:
        clicks = 0
    else:
        clicks = results[0]['SUM(clicks)'] if results[0]['SUM(clicks)'] is not None else 0

    connection.close()

    return clicks
