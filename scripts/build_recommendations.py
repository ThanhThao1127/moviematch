
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from sklearn.neighbors import NearestNeighbors


BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
RAW_DATA_DIR = DATA_DIR / "ml-latest-small"

MOVIES_PATH = RAW_DATA_DIR / "movies.csv"
RATINGS_PATH = RAW_DATA_DIR / "ratings.csv"

MOVIES_OUTPUT_PATH = DATA_DIR / "movies_ready.csv"
SIMILARITIES_OUTPUT_PATH = DATA_DIR / "similarities_ready.csv"

MIN_RATINGS_PER_MOVIE = 10
MIN_COMMON_RATERS = 3
SIGNIFICANCE_THRESHOLD = 10
CANDIDATE_K = 60
FINAL_K = 20


def load_data():
    print("Đang đọc dữ liệu MovieLens...")

    if not MOVIES_PATH.exists():
        raise FileNotFoundError(f"Không tìm thấy: {MOVIES_PATH}")

    if not RATINGS_PATH.exists():
        raise FileNotFoundError(f"Không tìm thấy: {RATINGS_PATH}")

    movies = pd.read_csv(MOVIES_PATH)
    ratings = pd.read_csv(RATINGS_PATH)

    print(f"Số phim ban đầu: {len(movies):,}")
    print(f"Số lượt đánh giá ban đầu: {len(ratings):,}")

    return movies, ratings


def build_movie_metadata(movies, ratings):
    print("Đang xử lý thông tin phim...")

    statistics = ratings.groupby("movieId").agg(
        average_rating=("rating", "mean"),
        rating_count=("rating", "count")
    ).reset_index()

    result = movies.merge(
        statistics,
        on="movieId",
        how="left"
    )

    result["average_rating"] = result["average_rating"].fillna(0)
    result["rating_count"] = result["rating_count"].fillna(0).astype(int)

    result = result[
        [
            "movieId",
            "title",
            "genres",
            "average_rating",
            "rating_count"
        ]
    ].rename(columns={"movieId": "movie_id"})

    return result


def build_user_centered_matrix(ratings):
    print("Đang tính điểm đánh giá đã hiệu chỉnh theo người dùng...")

    user_means = ratings.groupby("userId")["rating"].transform("mean")

    centered = ratings.copy()

    centered["adjusted_rating"] = (
        centered["rating"] - user_means
    )

    return centered


def build_similarity_matrix(centered):
    user_ids, user_index = pd.factorize(centered["userId"])
    movie_ids, movie_index = pd.factorize(centered["movieId"])

    adjusted_matrix = csr_matrix(
        (
            centered["adjusted_rating"].astype(float).to_numpy(),
            (user_ids, movie_ids)
        ),
        shape=(len(user_index), len(movie_index))
    )

    observed_matrix = csr_matrix(
        (
            np.ones(len(centered), dtype=np.float32),
            (user_ids, movie_ids)
        ),
        shape=(len(user_index), len(movie_index))
    )

    movie_id_values = np.asarray(movie_index)

    return (
        adjusted_matrix.T.tocsr(),
        observed_matrix.T.tocsr(),
        movie_id_values
    )


def build_recommendations(movie_matrix, movie_observed, movie_id_values):
    print("Đang xây dựng mô hình NearestNeighbors...")

    candidate_k = min(
        CANDIDATE_K + 1,
        movie_matrix.shape[0]
    )

    model = NearestNeighbors(
        n_neighbors=candidate_k,
        metric="cosine",
        algorithm="brute",
        n_jobs=-1
    )

    model.fit(movie_matrix)

    print("Đang tìm các phim tương tự...")
    distances, indices = model.kneighbors(movie_matrix)

    rows = []

    total_movies = movie_matrix.shape[0]

    for movie_position in range(total_movies):
        current_movie_id = int(movie_id_values[movie_position])

        current_raters = movie_observed.getrow(movie_position)

        candidates = []

        for distance, neighbor_position in zip(
            distances[movie_position],
            indices[movie_position]
        ):
            if neighbor_position == movie_position:
                continue

            raw_similarity = 1.0 - float(distance)

            if raw_similarity <= 0:
                continue

            neighbor_raters = movie_observed.getrow(
                neighbor_position
            )

            common_raters = current_raters.multiply(
                neighbor_raters
            ).count_nonzero()

            if common_raters < MIN_COMMON_RATERS:
                continue

            significance = min(
                common_raters / SIGNIFICANCE_THRESHOLD,
                1.0
            )

            weighted_similarity = raw_similarity * significance

            if weighted_similarity <= 0:
                continue

            candidates.append(
                (
                    int(movie_id_values[neighbor_position]),
                    weighted_similarity,
                    common_raters
                )
            )

        candidates.sort(
            key=lambda item: item[1],
            reverse=True
        )

        for rank, (similar_movie_id, score, common_raters) in enumerate(
            candidates[:FINAL_K],
            start=1
        ):
            rows.append({
                "movie_id": current_movie_id,
                "similar_movie_id": similar_movie_id,
                "similarity": score,
                "common_raters": common_raters,
                "rank": rank
            })

        if (movie_position + 1) % 500 == 0:
            print(
                f"Đã xử lý {movie_position + 1:,}/{total_movies:,} phim"
            )

    return pd.DataFrame(
        rows,
        columns=[
            "movie_id",
            "similar_movie_id",
            "similarity",
            "common_raters",
            "rank"
        ]
    )


def build_pipeline():
    movies, ratings = load_data()

    print("\nĐang lọc phim theo số lượt đánh giá...")

    movie_counts = ratings.groupby("movieId").size()

    valid_movies = movie_counts[
        movie_counts >= MIN_RATINGS_PER_MOVIE
    ].index

    filtered_ratings = ratings[
        ratings["movieId"].isin(valid_movies)
    ].copy()

    valid_movie_ids = set(valid_movies)

    filtered_movies = movies[
        movies["movieId"].isin(valid_movie_ids)
    ].copy()

    print(f"Số phim đủ điều kiện: {len(filtered_movies):,}")
    print(f"Số lượt đánh giá được sử dụng: {len(filtered_ratings):,}")

    movie_metadata = build_movie_metadata(
        filtered_movies,
        filtered_ratings
    )

    centered = build_user_centered_matrix(filtered_ratings)

    movie_matrix, movie_observed, movie_id_values = (
        build_similarity_matrix(centered)
    )

    similarities = build_recommendations(
        movie_matrix,
        movie_observed,
        movie_id_values
    )

    print("\nĐang lưu kết quả...")

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    movie_metadata.to_csv(
        MOVIES_OUTPUT_PATH,
        index=False
    )

    similarities.to_csv(
        SIMILARITIES_OUTPUT_PATH,
        index=False
    )

    print("\n========== HOÀN TẤT ==========")
    print(f"Số phim: {len(movie_metadata):,}")
    print(f"Số cặp phim tương đồng: {len(similarities):,}")
    print(f"File thông tin phim: {MOVIES_OUTPUT_PATH}")
    print(f"File kết quả gợi ý: {SIMILARITIES_OUTPUT_PATH}")


if __name__ == "__main__":
    build_pipeline()
