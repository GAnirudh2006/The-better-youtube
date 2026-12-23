# The Better YouTube

A Flask video catalogue with keyword search, YouTube embeds, MySQL accounts, MongoDB video data, and optional Neo4j recommendations.

## Requirements

- Python 3.10 or newer
- MongoDB running locally on port 27017
- MySQL with a `VIDEOS` database and a `users` table
- Neo4j running locally on Bolt port 7687

## Setup on Windows

1. Create and activate a virtual environment:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. Install dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. Create your local settings file and edit it with your own database credentials:

   ```powershell
   Copy-Item .env.example .env
   ```

   `.env` is ignored by Git. Do not commit credentials or tokens.

4. Ensure the MySQL `VIDEOS` database has a `users` table with `username` and `password` columns.

5. Import the bundled video data into MongoDB. Run this once per database; it is safe to rerun:

   ```powershell
   python -c "from mongodb import MongoDB; MongoDB().insert_to_db()"
   ```

6. Start the app from the repository root:

   ```powershell
   python app.py
   ```

   Open `http://127.0.0.1:5000`.

The app's current search ranks local video titles, tags, and descriptions. It does not search all of YouTube.