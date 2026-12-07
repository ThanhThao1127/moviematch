import os
from pathlib import Path
from dotenv import load_dotenv

import pandas as pd
import psycopg


BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"

MOVIES_PATH = DATA_DIR / "movies_ready.csv"
SIMILARITIES_PATH = DATA_DIR / "similarities_ready.csv"
SCHEMA_PATH = BASE_DIR / "scripts" / "schema.sql"
load_dotenv(BASE_DIR / ".env.neon", override=True)

def get_database_url():
    url = os.getenv("DATABASE_URL")

    if not url:
        raise RuntimeError("Chưa cấu hình DATABASE_URL.")

    # Chuyển URL từ SQLAlchemy sang định dạng psycopg
    url = url.replace("postgresql+psycopg://", "postgresql://", 1)

    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)

    return url


def load_schema(conn):
    schema = SCHEMA_PATH.read_text(encoding="utf-8")

    with conn.cursor() as cursor:
        cursor.execute(schema)

    conn.commit()
    print("Đã tạo/kiểm tra cấu trúc database.")


def load_movies(conn):
    movies = pd.read_csv(MOVIES_PATH)

    records = [
        (
            int(row.movie_id),
            str(row.title),
            str(row.genres),
            float(row.average_rating),
            int(row.rating_count)
        )
        for row in movies.itertuples(index=False)
    ]

    with conn.cursor() as cursor:
        cursor.execute("""
            CREATE TEMP TABLE temp_movies (
                movie_id INTEGER,
                title VARCHAR(500),
                genres VARCHAR(500),
                average_rating DOUBLE PRECISION,
                rating_count INTEGER
            ) ON COMMIT DROP
        """)

        with cursor.copy("""
            COPY temp_movies (
                movie_id,
                title,
                genres,
                average_rating,
                rating_count
            )
            FROM STDIN
        """) as copy:
            for record in records:
                copy.write_row(record)

        cursor.execute("""
            INSERT INTO movies (
                movie_id,
                title,
                genres,
                average_rating,
                rating_count
            )
            SELECT
                movie_id,
                title,
                genres,
                average_rating,
                rating_count
            FROM temp_movies
            ON CONFLICT (movie_id)
            DO UPDATE SET
                title = EXCLUDED.title,
                genres = EXCLUDED.genres,
                average_rating = EXCLUDED.average_rating,
                rating_count = EXCLUDED.rating_count
        """)

    conn.commit()
    print("Đã nạp dữ liệu phim:", len(records))


def load_similarities(conn):
    similarities = pd.read_csv(SIMILARITIES_PATH)

    records = [
        (
            int(row.movie_id),
            int(row.similar_movie_id),
            float(row.similarity),
            int(row.common_raters),
            int(row.rank)
        )
        for row in similarities.itertuples(index=False)
    ]

    with conn.cursor() as cursor:
        cursor.execute("TRUNCATE TABLE movie_similarities")

        with cursor.copy("""
            COPY movie_similarities (
                movie_id,
                similar_movie_id,
                similarity,
                common_raters,
                rank
            )
            FROM STDIN
        """) as copy:
            for record in records:
                copy.write_row(record)

    conn.commit()
    print("Đã nạp các cặp phim tương đồng:", len(records))


def main():
    database_url = get_database_url()

    if not MOVIES_PATH.exists():
        raise FileNotFoundError(f"Không tìm thấy: {MOVIES_PATH}")

    if not SIMILARITIES_PATH.exists():
        raise FileNotFoundError(f"Không tìm thấy: {SIMILARITIES_PATH}")

    with psycopg.connect(database_url) as conn:
        load_schema(conn)
        load_movies(conn)
        load_similarities(conn)

    print("Hoàn tất nạp dữ liệu vào PostgreSQL.")


if __name__ == "__main__":
    main()
