import csv
from pathlib import Path
import chess
import duckdb
import pyarrow as pa

ROOT = Path('data/processed')
OUT = ROOT / 'gambit_decisions'
OUT.mkdir(parents=True, exist_ok=True)

with open('data/reference/gambits.csv', newline='', encoding='utf-8') as f:
    catalogue = list(csv.DictReader(f))

# Validate the entire catalogue before writing any output.
definitions = []
for row in catalogue:
    board = chess.Board()
    prefix = []
    for san in row['offer_san'].split():
        move = board.parse_san(san)
        prefix.append(move.uci())
        board.push(move)
    if row['offering_side'] not in ('white', 'black') or board.turn == (row['offering_side'] == 'white'):
        raise ValueError(f"Invalid offering side: {row['gambit_id']}")
    accepts = []
    for san in filter(None, row['acceptance_san'].split(';')):
        move = board.parse_san(san)
        if not board.is_capture(move):
            raise ValueError(f"Not a capture: {row['gambit_id']} {san}")
        accepts.append(move.uci())
    definitions.append(dict(**row, prefix=prefix, accepts=accepts,
                            offer_ply=len(prefix),
                            san_map={m.uci(): board.san(m) for m in board.legal_moves}))

if len({d['gambit_id'] for d in definitions}) != len(definitions):
    raise ValueError('Duplicate gambit IDs')

# Explicit types also support empty acceptance lists.
schema = pa.schema([(k, pa.string()) for k in ('gambit_id','gambit_name','offering_side','offer_san','acceptance_san','offered_piece','notes')] + [
    ('prefix', pa.list_(pa.string())), ('accepts', pa.list_(pa.string())),
    ('offer_ply', pa.int32()), ('san_map', pa.map_(pa.string(), pa.string()))])
for d in definitions:
    d['san_map'] = list(d['san_map'].items())
con = duckdb.connect()
con.register('catalogue', pa.Table.from_pylist(definitions, schema=schema))

query = '''
WITH matched AS (
    SELECT g.*, c.gambit_id, c.gambit_name, c.offering_side,
           c.offer_san, c.acceptance_san, c.offered_piece, c.notes AS gambit_notes,
           c.offer_ply, c.accepts, c.san_map,
           CASE WHEN c.offering_side = 'white' THEN 'black' ELSE 'white' END AS decision_side,
           g.moves[c.offer_ply + 1] AS decision_move_uci
    FROM games g JOIN catalogue c
      ON g.moves[1:c.offer_ply] = c.prefix
), decisions AS (
    SELECT * EXCLUDE (accepts, san_map),
           CASE WHEN offering_side = 'white' THEN user_white ELSE user_black END AS offering_player,
           CASE WHEN offering_side = 'white' THEN elo_white ELSE elo_black END AS offering_elo,
           CASE WHEN decision_side = 'white' THEN user_white ELSE user_black END AS decision_player,
           CASE WHEN decision_side = 'white' THEN elo_white ELSE elo_black END AS decision_elo,
           CASE WHEN decision_move_uci IS NOT NULL THEN offer_ply + 1 END AS decision_ply,
           map_extract_value(san_map, decision_move_uci) AS decision_move_san,
           CASE WHEN decision_move_uci IS NULL OR len(accepts) = 0 THEN NULL
                ELSE list_contains(accepts, decision_move_uci) END AS accepted,
           CASE WHEN decision_move_uci IS NULL THEN 'no_response'
                WHEN len(accepts) = 0 THEN 'undefined'
                WHEN list_contains(accepts, decision_move_uci) THEN 'accept'
                ELSE 'decline' END AS decision_status,
           CASE WHEN result = '1/2-1/2' THEN 'draw'
                WHEN result = '1-0' THEN CASE WHEN decision_side = 'white' THEN 'win' ELSE 'loss' END
                WHEN result = '0-1' THEN CASE WHEN decision_side = 'black' THEN 'win' ELSE 'loss' END
                ELSE 'unknown' END AS decision_outcome
    FROM matched
)
SELECT *,
       TRY_STRPTIME(date || ' ' || time, '%Y.%m.%d %H:%M:%S')
           AT TIME ZONE 'UTC' AS game_timestamp,
       decision_elo - offering_elo AS elo_difference,
       CASE decision_outcome WHEN 'win' THEN 1.0 WHEN 'loss' THEN 0.0 WHEN 'draw' THEN 0.5 END AS decision_score
FROM decisions
'''

files = sorted((ROOT / 'games').glob('*.parquet'))
if not files:
    raise FileNotFoundError('No processed game files found')
for source in files:
    con.read_parquet(str(source)).create_view('games', replace=True)
    target = OUT / source.name
    temporary = target.with_suffix('.parquet.tmp')
    con.sql(query).write_parquet(str(temporary), compression='zstd')
    temporary.replace(target)
    n = con.read_parquet(str(target)).count('*').fetchall()[0][0]
    print(f'{target.name}: {n:,} gambit opportunities')
con.close()
