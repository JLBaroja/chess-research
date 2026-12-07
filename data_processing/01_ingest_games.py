from pathlib import Path

import chess.pgn
import zstandard as zstd
import pyarrow as pa
import pyarrow.parquet as pq


RAW_DIR = Path("data/raw")
OUTPUT_DIR = Path("data/processed/games")
BATCH_SIZE = 10_000


SCHEMA = pa.schema([
    ("game_id", pa.string()),
    ("user_white", pa.string()),
    ("user_black", pa.string()),
    ("elo_white", pa.int32()),
    ("elo_black", pa.int32()),
    ("rating_diff_white", pa.int32()),
    ("rating_diff_black", pa.int32()),
    ("date", pa.string()),
    ("time", pa.string()),
    ("event", pa.string()),
    ("eco", pa.string()),
    ("opening", pa.string()),
    ("result", pa.string()),
    ("termination", pa.string()),
    ("time_control", pa.string()),
    ("checkmate", pa.bool_()),
    ("stalemate", pa.bool_()),
    ("insufficient_material", pa.bool_()),
    ("n_plies", pa.int32()),
    ("n_moves", pa.int32()),
    ("moves", pa.list_(pa.string())),
    ("parse_error", pa.bool_()),
])


def to_int(value):
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


def extract_game(game):

    headers = game.headers
    moves = [move.uci() for move in game.mainline_moves()]
    board = game.end().board()

    return {
        "game_id": headers.get("Site", "").rstrip("/").split("/")[-1],
        "user_white": headers.get("White"),
        "user_black": headers.get("Black"),
        "elo_white": to_int(headers.get("WhiteElo")),
        "elo_black": to_int(headers.get("BlackElo")),
        "rating_diff_white": to_int(headers.get("WhiteRatingDiff")),
        "rating_diff_black": to_int(headers.get("BlackRatingDiff")),
        "date": headers.get("UTCDate"),
        "time": headers.get("UTCTime"),
        "event": headers.get("Event"),
        "eco": headers.get("ECO"),
        "opening": headers.get("Opening"),
        "result": headers.get("Result"),
        "termination": headers.get("Termination"),
        "time_control": headers.get("TimeControl"),
        "checkmate": board.is_checkmate(),
        "stalemate": board.is_stalemate(),
        "insufficient_material": board.is_insufficient_material(),
        "n_plies": len(moves),
        "n_moves": (len(moves) + 1) // 2,
        "moves": moves,
        "parse_error": bool(game.errors),
    }


def process_file(input_path):

    output_path = OUTPUT_DIR / input_path.name.replace(
        ".pgn.zst", ".parquet"
    )

    temp_path = output_path.with_suffix(".parquet.tmp")

    print(f"\nProcessing: {input_path.name}")

    batch = []
    count = 0

    with (
        zstd.open(input_path, mode="rt", encoding="utf-8") as file,
        pq.ParquetWriter(
            temp_path, SCHEMA, compression="zstd"
        ) as writer,
    ):

        while True:

            game = chess.pgn.read_game(file)

            if game is None:
                break

            batch.append(extract_game(game))
            count += 1

            if len(batch) >= BATCH_SIZE:

                table = pa.Table.from_pylist(batch, schema=SCHEMA)
                writer.write_table(table)

                batch.clear()

                print(f"Games processed: {count:,}", flush=True)

        # Write remaining games
        if batch:
            table = pa.Table.from_pylist(batch, schema=SCHEMA)
            writer.write_table(table)

    temp_path.replace(output_path)

    print(f"Total games: {count:,}")
    print(f"Saved to: {output_path}")


def main():

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for input_path in sorted(RAW_DIR.glob("*.pgn.zst")):
        process_file(input_path)


if __name__ == "__main__":
    main()
