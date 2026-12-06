
from pathlib import Path

import pandas as pd
from sqlalchemy import select, func

from app.database import Base, engine, SessionLocal
from app.models import Movie, MovieSimilarity


BASE_DIR = Path(__file__).resolve().parents[1]

MOVIES_PATH = BASE_DIR / "data" / "movies_ready.csv"
SIMILARITIES_PATH = BASE_DIR / "data" / "similarities_ready.csv"


def import_data():
    print("Đang đọc dữ liệu CSV...")

    movies_df = pd.read_csv(MOVIES_PATH)
    similarities_df = pd.read_csv(SIMILARITIES_PATH)

    print(f"Số phim: {len(movies_df)}")
    print(f"Số bản ghi tương đồng: {len(similarities_df)}")

    # Kiểm tra dữ liệu đầu vào
    required_movie_columns = {
        "movie_id", "title", "genres",
        "average_rating", "rating_count"
    }

    required_similarity_columns = {
        "movie_id", "similar_movie_id", "similarity",
        "common_raters", "rank"
    }

    if not required_movie_columns.issubset(movies_df.columns):
        raise ValueError("CSV movies thiếu cột bắt buộc.")

    if not required_similarity_columns.issubset(similarities_df.columns):
        raise ValueError("CSV similarities thiếu cột bắt buộc.")

    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        existing_movies = db.query(func.count(Movie.movie_id)).scalar()
        existing_similarities = db.query(
            func.count(MovieSimilarity.id)
        ).scalar()

        if existing_movies or existing_similarities:
            raise RuntimeError(
                "Database đã có dữ liệu. "
                "Dừng import để tránh nhập trùng hoặc ghi đè."
            )

        movie_ids = set(movies_df["movie_id"].tolist())

        if not set(similarities_df["movie_id"]).issubset(movie_ids):
            raise ValueError("Có movie_id trong similarities không tồn tại.")

        if not set(similarities_df["similar_movie_id"]).issubset(movie_ids):
            raise ValueError(
                "Có similar_movie_id không tồn tại trong movies."
            )

        print("Đang nhập danh sách phim...")

        movie_records = movies_df.where(
            pd.notna(movies_df), None
        ).to_dict("records")

        db.add_all([
            Movie(**record)
            for record in movie_records
        ])

        db.flush()

        print("Đang nhập dữ liệu tương đồng...")

        similarity_records = similarities_df.to_dict("records")

        db.add_all([
            MovieSimilarity(**record)
            for record in similarity_records
        ])

        db.commit()

        print("\nIMPORT THÀNH CÔNG!")
        print("Movies:", db.query(Movie).count())
        print("Similarities:", db.query(MovieSimilarity).count())


if __name__ == "__main__":
    import_data()
