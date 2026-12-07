import duckdb

con = duckdb.connect()

con.sql("""
    CREATE VIEW games AS
    SELECT *
    FROM read_parquet('data/processed/games/*.parquet')
""")

con.sql("""
    SELECT
        COUNT(*) AS n_games,
        COUNT(DISTINCT game_id) AS n_unique_games,
        COUNT(*) - COUNT(DISTINCT game_id) AS n_duplicate_ids,
        COUNT(*) FILTER (WHERE parse_error) AS n_parse_errors,
        COUNT(*) FILTER (WHERE elo_white IS NULL) AS n_missing_elo_white,
        COUNT(*) FILTER (WHERE elo_black IS NULL) AS n_missing_elo_black,
        COUNT(*) FILTER (WHERE n_plies = 0) AS n_empty_games,
        MIN(n_plies) AS min_plies,
        AVG(n_plies) AS mean_plies,
        MAX(n_plies) AS max_plies
    FROM games
""").show()

columns = [
    row[0]
    for row in con.sql("DESCRIBE games").fetchall()
]

for column in columns:

    n_missing = con.sql(f"""
        SELECT COUNT(*)
        FROM games
        WHERE "{column}" IS NULL
           OR CAST("{column}" AS VARCHAR)
              IN ('', '?', '??', '????.??.??')
    """).fetchall()[0][0]

    print(f"{column:<25} {n_missing:>10,}")

con.sql("""
    SELECT
        game_id,
        date,
        user_white,
        user_black,
        elo_white,
        elo_black,
        result,
        termination,
        opening,
        n_plies
    FROM games
    WHERE elo_white IS NULL
       OR elo_black IS NULL
       OR n_plies = 0
    LIMIT 20
""").show(max_rows=20, max_width=200)

con.sql("""
    SELECT
        elo_white IS NULL AS missing_white,
        elo_black IS NULL AS missing_black,
        n_plies = 0 AS empty_game,
        COUNT(*) AS n_games
    FROM games
    GROUP BY ALL
    ORDER BY n_games DESC
""").show()

con.close()
