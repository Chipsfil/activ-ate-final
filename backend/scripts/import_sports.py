"""Import frontend/assets/data/sports.json into PostgreSQL.

Run from the repository root after applying schema.sql:
    python backend/scripts/import_sports.py
"""

import json
import sys
from pathlib import Path

import psycopg

# Let this script find backend/config.py.
sys.path.insert(0, str(Path(__file__).parents[1]))
from config import DATABASE_URL

# Read the same sports catalogue that the frontend uses.
source = Path(__file__).parents[2] / "frontend/assets/data/sports.json"
with source.open(encoding="utf-8") as handle:
    items = json.load(handle)["items"]

# Save everything at the end; if something fails, nothing is saved.
with psycopg.connect(DATABASE_URL) as connection:
    for item in items:
        # Add new sports and update the ones already there, so the script can run more than once.
        connection.execute(
            """INSERT INTO sports(id,name,met,aliases)
               VALUES(%s,%s,%s,%s)
               ON CONFLICT(id) DO UPDATE SET name=EXCLUDED.name,
                 met=EXCLUDED.met,
                 aliases=EXCLUDED.aliases""",
            (
                item["id"],
                item["name"],
                item.get("met", 6),
                item.get("aliases", []),
            ),
        )
print(f"Imported {len(items)} sports.")
