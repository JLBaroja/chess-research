import duckdb

con = duckdb.connect()

con.sql("""
    CREATE VIEW decisions AS
    SELECT *
    FROM read_parquet(
        'data/processed/gambit_decisions/*.parquet'
    )
""")

# 1. Dataset dimensions and unique identifiers

con.sql("""
    SELECT
        COUNT(*) AS n_decisions,
        COUNT(DISTINCT game_id) AS n_games,
        COUNT(DISTINCT decision_player) AS n_decision_players,
        COUNT(DISTINCT offering_player) AS n_offering_players,
        COUNT(DISTINCT gambit_id) AS n_gambits,
        COUNT(DISTINCT (game_id, gambit_id, offer_ply))
            AS n_unique_decisions
    FROM decisions
""").show()

# 2. Inspect the dataset structure

con.sql("DESCRIBE decisions").show(max_rows=100)

# 3. Missing information relevant to longitudinal analyses

con.sql("""
    SELECT
        COUNT(*) FILTER (
            WHERE game_timestamp IS NULL
        ) AS missing_timestamp,

        COUNT(*) FILTER (
            WHERE decision_player IS NULL
               OR decision_player IN ('', '?')
        ) AS missing_player,

        COUNT(*) FILTER (
            WHERE decision_elo IS NULL
        ) AS missing_elo,

        MIN(game_timestamp) AS earliest_game,
        MAX(game_timestamp) AS latest_game
    FROM decisions
""").show()

# 4. Decision classifications

con.sql("""
    SELECT
        decision_status,
        COUNT(*) AS n
    FROM decisions
    GROUP BY decision_status
    ORDER BY n DESC
""").show()

# 5. Game outcomes

con.sql("""
    SELECT
        decision_status,
        decision_outcome,
        COUNT(*) AS n
    FROM decisions
    GROUP BY decision_status, decision_outcome
    ORDER BY decision_status, decision_outcome
""").show(max_rows=30)

# 6. Games containing multiple gambit opportunities

con.sql("""
    WITH game_counts AS (
        SELECT
            game_id,
            COUNT(*) AS n_opportunities
        FROM decisions
        GROUP BY game_id
    )
    SELECT
        n_opportunities,
        COUNT(*) AS n_games
    FROM game_counts
    GROUP BY n_opportunities
    ORDER BY n_opportunities
""").show()

# 7. Players with the most observed gambit decisions

con.sql("""
    SELECT
        decision_player,
        COUNT(*) AS n_decisions,
        COUNT(DISTINCT gambit_id) AS n_gambits,
        MIN(game_timestamp) AS first_game,
        MAX(game_timestamp) AS last_game
    FROM decisions
    WHERE decision_player IS NOT NULL
      AND decision_player NOT IN ('', '?')
    GROUP BY decision_player
    ORDER BY n_decisions DESC
    LIMIT 20
""").show(max_rows=20, max_width=150)

con.sql("""
    WITH player_counts AS (
        SELECT
            decision_player,
            COUNT(*) AS n
        FROM decisions
        WHERE decision_status IN ('accept', 'decline')
          AND decision_player IS NOT NULL
          AND decision_player NOT IN ('', '?')
        GROUP BY decision_player
    )
    SELECT
        COUNT(*) AS n_players,
        MIN(n) AS min_decisions,
        AVG(n) AS mean_decisions,
        MEDIAN(n) AS median_decisions,
        QUANTILE_CONT(n, 0.75) AS q75,
        QUANTILE_CONT(n, 0.90) AS q90,
        QUANTILE_CONT(n, 0.95) AS q95,
        QUANTILE_CONT(n, 0.99) AS q99,
        MAX(n) AS max_decisions
    FROM player_counts
""").show()

con.sql("""
    WITH player_counts AS (
        SELECT
            decision_player,
            COUNT(*) AS n
        FROM decisions
        WHERE decision_status IN ('accept', 'decline')
          AND decision_player IS NOT NULL
          AND decision_player NOT IN ('', '?')
        GROUP BY decision_player
    )
    SELECT
        threshold,
        COUNT(*) FILTER (
            WHERE n >= threshold
        ) AS n_players
    FROM player_counts
    CROSS JOIN (
        VALUES (1), (5), (10), (20), (30),
               (50), (100), (150), (200)
    ) AS thresholds(threshold)
    GROUP BY threshold
    ORDER BY threshold
""").show()

con.sql("""
    WITH player_gambit_counts AS (
        SELECT
            decision_player,
            gambit_id,
            COUNT(*) AS n
        FROM decisions
        WHERE decision_status IN ('accept', 'decline')
          AND decision_player IS NOT NULL
          AND decision_player NOT IN ('', '?')
        GROUP BY decision_player, gambit_id
    )
    SELECT
        threshold,
        COUNT(*) FILTER (
            WHERE n >= threshold
        ) AS n_player_gambit_pairs,
        COUNT(DISTINCT decision_player) FILTER (
            WHERE n >= threshold
        ) AS n_players,
        COUNT(DISTINCT gambit_id) FILTER (
            WHERE n >= threshold
        ) AS n_gambits
    FROM player_gambit_counts
    CROSS JOIN (
        VALUES (1), (5), (10), (20), (30),
               (50), (100), (150), (200)
    ) AS thresholds(threshold)
    GROUP BY threshold
    ORDER BY threshold
""").show()

con.sql("""
    WITH player_gambit_counts AS (
        SELECT
            gambit_id,
            gambit_name,
            decision_player,
            COUNT(*) AS n
        FROM decisions
        WHERE decision_status IN ('accept', 'decline')
          AND decision_player IS NOT NULL
          AND decision_player NOT IN ('', '?')
        GROUP BY gambit_id, gambit_name, decision_player
    )
    SELECT
        gambit_name,
        SUM(n) AS n_decisions,
        COUNT(*) AS n_players,
        ROUND(AVG(n), 2) AS mean_n,
        MEDIAN(n) AS median_n,
        MAX(n) AS max_n,
        COUNT(*) FILTER (WHERE n >= 10) AS n_ge_10,
        COUNT(*) FILTER (WHERE n >= 20) AS n_ge_20,
        COUNT(*) FILTER (WHERE n >= 50) AS n_ge_50,
        COUNT(*) FILTER (WHERE n >= 100) AS n_ge_100
    FROM player_gambit_counts
    GROUP BY gambit_id, gambit_name
    ORDER BY n_decisions DESC
""").show(max_rows=50, max_width=180)

con.close()
