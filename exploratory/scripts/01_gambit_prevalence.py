import duckdb

con = duckdb.connect()

con.sql("""
    CREATE VIEW games AS
    SELECT *
    FROM read_parquet('data/processed/games/*.parquet')
""")

# Overall gambit prevalence based on opening names

con.sql("""
    SELECT
        COUNT(*) AS n_games,
        COUNT(*) FILTER (
            WHERE opening ILIKE '%gambit%'
        ) AS n_gambit_games,
        ROUND(
            100.0 * COUNT(*) FILTER (
                WHERE opening ILIKE '%gambit%'
            ) / COUNT(*),
            4
        ) AS pct_gambit
    FROM games
""").show()

# Gambit frequencies by recorded opening name

con.sql("""
    SELECT
        opening,
        COUNT(*) AS n_games,
        ROUND(
            100.0 * COUNT(*) /
            (SELECT COUNT(*) FROM games),
            4
        ) AS pct_all_games
    FROM games
    WHERE opening ILIKE '%Budapest%'
    GROUP BY opening
    ORDER BY n_games DESC, opening
    LIMIT 500
""").show(max_rows=500, max_width=180)

# Evans Gambit variations

con.sql("""
    SELECT opening, COUNT(*) AS n_games
    FROM games
    WHERE opening ILIKE '%Evans%'
    GROUP BY opening
    ORDER BY n_games DESC, opening
""").show(max_rows=100)

# Selected gambit families (name-based, potentially overlapping)

gambits = [
    "Queen's Gambit", "King's Gambit", "Evans Gambit",
    "Smith-Morra Gambit", "Danish Gambit", "Englund Gambit",
    "Elephant Gambit", "Tennison Gambit", "Budapest Gambit",
    "Benko Gambit", "Latvian Gambit", "From's Gambit",
    "Wing Gambit", "Blackmar-Diemer Gambit", "Albin Countergambit",
    "Falkbeer Countergambit", "Scotch Gambit", "Urusov Gambit",
    "Stafford Gambit", "Vienna Gambit",
]

n_games = con.sql("SELECT COUNT(*) FROM games").fetchall()[0][0]
results = []

for gambit in gambits:
    count = con.execute("""
        SELECT COUNT(*)
        FROM games
        WHERE opening ILIKE ?
    """, [f"%{gambit}%"]).fetchall()[0][0]
    results.append((gambit, count))

print("\nGAMBIT FAMILY FREQUENCIES\n")
print(f"{'Gambit':<30}{'Games':>10}{'% of all':>12}")

for gambit, count in sorted(results, key=lambda x: x[1], reverse=True):
    pct = 100 * count / n_games if n_games else 0
    print(f"{gambit:<30}{count:>10,}{pct:>11.4f}%")

con.sql("""
    SELECT
        moves[1:6] AS first_six_plies,
        COUNT(*) AS n_games
    FROM games
    WHERE opening ILIKE '%Smith-Morra%'
    GROUP BY first_six_plies
    ORDER BY n_games DESC
    LIMIT 30
""").show(max_rows=30, max_width=180)

con.close()
