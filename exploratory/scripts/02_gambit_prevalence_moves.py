import csv
import chess
import duckdb

with open('data/reference/gambits.csv', newline='', encoding='utf-8') as f:
    catalogue = list(csv.DictReader(f))

con = duckdb.connect()
con.sql("""
    CREATE VIEW games AS
    SELECT * FROM read_parquet('data/processed/games/*.parquet')
""")
n_games = con.execute('SELECT COUNT(*) FROM games').fetchall()[0][0]
results = []
for row in catalogue:
    board = chess.Board()
    prefix = []
    try:
        for san in row['offer_san'].split():
            move = board.parse_san(san)
            prefix.append(move.uci())
            board.push(move)
        assert board.turn != (row['offering_side'] == 'white')
        accepts = []
        for san in filter(None, row['acceptance_san'].split(';')):
            move = board.parse_san(san)
            if not board.is_capture(move):
                raise ValueError(f'Not a capture: {san}')
            accepts.append(move.uci())
    except (ValueError, AssertionError) as exc:
        print(f"INVALID: {row['gambit_name']}: {exc}")
        continue
    k = len(prefix)
    offered, responded, accepted = con.execute(f"""
        SELECT COUNT(*),
               COUNT(*) FILTER (WHERE len(moves) > {k}),
               COUNT(*) FILTER (WHERE list_contains(?, moves[{k+1}]))
        FROM games
        WHERE moves[1:{k}] = ?
    """, [accepts, prefix]).fetchall()[0]
    declined = responded - accepted if accepts else None
    pct_a = 100 * accepted / responded if accepts and responded else None
    results.append(dict(gambit=row['gambit_name'], side=row['offering_side'],
                        offered=offered, accepted=accepted if accepts else None,
                        declined=declined, no_response=offered-responded,
                        pct_games=100*offered/n_games, pct_accepted=pct_a))

results.sort(key=lambda r: r['offered'], reverse=True)
print(f'\nTotal games: {n_games:,}\n')
print(f"{'Gambit':34} {'Side':5} {'Offers':>9} {'Accept':>9} {'Decline':>9} {'No reply':>9} {'% Games':>9} {'% Accept':>9}")
for r in results:
    def fmt(key, decimals=False):
        v = r[key]
        return 'NA' if v is None else (f'{v:.4f}' if decimals else f'{v:,}')
    print(f"{r['gambit']:34} {r['side']:5} {fmt('offered'):>9} {fmt('accepted'):>9} {fmt('declined'):>9} {fmt('no_response'):>9} {fmt('pct_games', True):>9} {fmt('pct_accepted', True):>9}")
con.close()
