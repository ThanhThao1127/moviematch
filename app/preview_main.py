
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, Query, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates


# =====================================================
# 1. ĐƯỜNG DẪN DỮ LIỆU
# =====================================================

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent
DATA_DIR = PROJECT_DIR / "data"

MOVIES_PATH = DATA_DIR / "movies_ready.csv"
SIMILARITIES_PATH = DATA_DIR / "similarities_ready.csv"

if not MOVIES_PATH.exists():
    raise FileNotFoundError(f"Không tìm thấy file: {MOVIES_PATH}")

if not SIMILARITIES_PATH.exists():
    raise FileNotFoundError(f"Không tìm thấy file: {SIMILARITIES_PATH}")


# =====================================================
# 2. ĐỌC DỮ LIỆU CSV
# =====================================================

movies_df = pd.read_csv(MOVIES_PATH)
similarities_df = pd.read_csv(SIMILARITIES_PATH)

movies = movies_df.fillna({
    "genres": "",
    "average_rating": 0,
    "rating_count": 0
}).to_dict(orient="records")

movie_lookup = {
    int(movie["movie_id"]): movie
    for movie in movies
}

similarity_lookup = {}

for row in similarities_df.to_dict(orient="records"):
    source_id = int(row["movie_id"])
    similarity_lookup.setdefault(source_id, []).append(row)

for source_id in similarity_lookup:
    similarity_lookup[source_id].sort(
        key=lambda item: int(item["rank"])
    )


# =====================================================
# 3. TỔNG HỢP THỂ LOẠI
# =====================================================

genre_counts = {}

for movie in movies:
    genres = str(movie.get("genres", ""))

    for genre in genres.split("|"):
        genre = genre.strip()

        if genre and genre != "(no genres listed)":
            genre_counts[genre] = genre_counts.get(genre, 0) + 1

all_genres = sorted(genre_counts.keys())


# =====================================================
# 4. TỔNG HỢP PHIM ĐƯỢC GỢI Ý
# =====================================================

suggestion_counts = {}

for row in similarities_df.to_dict(orient="records"):
    similar_id = int(row["similar_movie_id"])
    suggestion_counts[similar_id] = (
        suggestion_counts.get(similar_id, 0) + 1
    )

suggested_movies = []

for movie_id, count in suggestion_counts.items():
    movie = movie_lookup.get(movie_id)

    if movie:
        suggested_movies.append({
            **movie,
            "recommendation_count": count
        })

suggested_movies.sort(
    key=lambda item: (
        item["recommendation_count"],
        item["average_rating"],
        item["rating_count"]
    ),
    reverse=True
)


# =====================================================
# 5. KHỞI TẠO FASTAPI
# =====================================================

app = FastAPI(
    title="MovieMatch Preview",
    description="Nền tảng khám phá và gợi ý phim",
    version="1.0.0"
)

app.mount(
    "/static",
    StaticFiles(directory=BASE_DIR / "static"),
    name="static"
)

templates = Jinja2Templates(
    directory=BASE_DIR / "templates"
)


# =====================================================
# 6. TRANG KIỂM TRA
# =====================================================

@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "MovieMatch Preview",
        "movies": len(movies),
        "similarity_pairs": len(similarities_df),
        "genres": len(all_genres)
    }


# =====================================================
# 7. TAB 1 - KHÁM PHÁ
# =====================================================

@app.get("/", response_class=HTMLResponse)
def home(
    request: Request,
    keyword: str = Query(default="")
):
    if keyword.strip():
        search_term = keyword.strip().casefold()

        filtered_movies = [
            movie for movie in movies
            if search_term in str(movie["title"]).casefold()
        ]
    else:
        filtered_movies = movies[:30]

    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "movies": filtered_movies[:30],
            "keyword": keyword
        }
    )


# =====================================================
# 8. TAB 2 - THỂ LOẠI
# =====================================================


@app.get("/genres", response_class=HTMLResponse)
def genres_page(
    request: Request,
    genre: str = Query(default="")
):
    if genre:
        filtered_movies = [
            movie for movie in movies
            if genre in str(movie.get("genres", "")).split("|")
        ]

        filtered_movies.sort(
            key=lambda item: (
                item["average_rating"],
                item["rating_count"]
            ),
            reverse=True
        )
    else:
        filtered_movies = sorted(
            movies,
            key=lambda item: (
                item["average_rating"],
                item["rating_count"]
            ),
            reverse=True
        )

    return templates.TemplateResponse(
        "genres.html",
        {
            "request": request,
            "genres": all_genres,
            "genre_counts": genre_counts,
            "selected_genre": genre,
            "movies": filtered_movies[:12]
        }
    )

# =====================================================
# 9. TAB 3 - PHIM NỔI BẬT
# =====================================================

@app.get("/featured", response_class=HTMLResponse)
def featured_page(request: Request):
    featured_movies = sorted(
        movies,
        key=lambda item: (
            item["average_rating"],
            item["rating_count"]
        ),
        reverse=True
    )

    popular_movies = sorted(
        movies,
        key=lambda item: item["rating_count"],
        reverse=True
    )

    return templates.TemplateResponse(
        "featured.html",
        {
            "request": request,
            "featured_movies": featured_movies[:30],
            "popular_movies": popular_movies[:30]
        }
    )


# =====================================================
# 10. TAB 4 - PHIM ĐƯỢC GỢI Ý
# =====================================================

@app.get("/suggested", response_class=HTMLResponse)
def suggested_page(request: Request):
    return templates.TemplateResponse(
        "suggested.html",
        {
            "request": request,
            "movies": suggested_movies[:60],
            "total_suggestions": len(suggested_movies)
        }
    )


# =====================================================
# 11. TAB 5 - GIỚI THIỆU
# =====================================================

@app.get("/about", response_class=HTMLResponse)
def about_page(request: Request):
    return templates.TemplateResponse(
        "about.html",
        {
            "request": request,
            "movie_count": len(movies),
            "similarity_count": len(similarities_df),
            "genre_count": len(all_genres)
        }
    )


# =====================================================
# 12. TRANG GỢI Ý TƯƠNG TỰ CỦA MỘT PHIM
# =====================================================

@app.get(
    "/recommendations/{movie_id}",
    response_class=HTMLResponse
)
def recommendations_page(
    movie_id: int,
    request: Request
):
    movie = movie_lookup.get(movie_id)

    if movie is None:
        raise HTTPException(
            status_code=404,
            detail="Không tìm thấy phim"
        )

    recommendations = []

    for row in similarity_lookup.get(movie_id, [])[:20]:
        similar_id = int(row["similar_movie_id"])
        similar_movie = movie_lookup.get(similar_id)

        if similar_movie is None:
            continue

        recommendations.append((
            similar_movie,
            float(row["similarity"]),
            int(row["common_raters"])
        ))

    return templates.TemplateResponse(
        "recommendations.html",
        {
            "request": request,
            "movie": movie,
            "recommendations": recommendations
        }
    )


# =====================================================
# 13. API - TÌM KIẾM PHIM
# =====================================================

@app.get("/api/movies")
def api_movies(
    q: str = Query(default=""),
    limit: int = Query(default=30, ge=1, le=100)
):
    if q.strip():
        search_term = q.strip().casefold()

        results = [
            movie for movie in movies
            if search_term in str(movie["title"]).casefold()
        ]
    else:
        results = movies

    return results[:limit]


# =====================================================
# 14. API - GỢI Ý PHIM TƯƠNG TỰ
# =====================================================

@app.get("/api/movies/{movie_id}/similar")
def api_similar_movies(
    movie_id: int,
    limit: int = Query(default=20, ge=1, le=20)
):
    movie = movie_lookup.get(movie_id)

    if movie is None:
        raise HTTPException(
            status_code=404,
            detail="Không tìm thấy phim"
        )

    results = []

    for row in similarity_lookup.get(movie_id, [])[:limit]:
        similar_id = int(row["similar_movie_id"])
        similar_movie = movie_lookup.get(similar_id)

        if similar_movie is None:
            continue

        results.append({
            **similar_movie,
            "similarity": round(float(row["similarity"]), 4),
            "common_raters": int(row["common_raters"])
        })

    return {
        "movie": movie,
        "recommendations": results
    }
