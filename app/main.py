
from pathlib import Path

from fastapi import (
    FastAPI,
    Depends,
    Request,
    Query,
    HTTPException,
)
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models import (
    Movie,
    MovieSimilarity,
    SearchHistory,
    MovieViewHistory,
)
from app import queries


# =========================================================
# 1. CẤU HÌNH ỨNG DỤNG
# =========================================================

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(
    title="MovieMatch",
    description="Nền tảng khám phá và gợi ý phim",
    version="1.0.0",
)

app.mount(
    "/static",
    StaticFiles(directory=BASE_DIR / "static"),
    name="static",
)

templates = Jinja2Templates(
    directory=BASE_DIR / "templates"
)


# =========================================================
# 2. HÀM HỖ TRỢ
# =========================================================

def movie_to_dict(movie):
    """
    Chuyển đối tượng Movie thành dictionary
    để truyền dữ liệu sang template.
    """
    return {
        "movie_id": movie.movie_id,
        "title": movie.title,
        "genres": movie.genres,
        "average_rating": movie.average_rating,
        "rating_count": movie.rating_count,
    }


def get_movie_catalog(db: Session):
    """
    Lấy toàn bộ danh sách phim từ database.
    """
    return (
        db.query(Movie)
        .order_by(Movie.title.asc())
        .all()
    )


def get_genre_statistics(movies):
    """
    Thống kê số lượng phim theo thể loại.
    """
    genre_counts = {}

    for movie in movies:
        if not movie.genres:
            continue

        genres = movie.genres.split("|")

        for genre in genres:
            genre = genre.strip()

            if genre:
                genre_counts[genre] = (
                    genre_counts.get(genre, 0) + 1
                )

    return sorted(
        genre_counts.items(),
        key=lambda item: item[1],
        reverse=True,
    )


# =========================================================
# 3. HEALTH CHECK
# =========================================================

@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    """
    Kiểm tra trạng thái hoạt động của MovieMatch.
    """

    movie_count = (
        db.query(func.count(Movie.movie_id))
        .scalar()
    )

    similarity_count = (
        db.query(func.count(MovieSimilarity.id))
        .scalar()
    )

    return {
        "status": "healthy",
        "service": "MovieMatch",
        "movies": movie_count,
        "similarity_pairs": similarity_count,
    }


# =========================================================
# 4. TRANG KHÁM PHÁ
# =========================================================

@app.get("/", response_class=HTMLResponse)
def home(
    request: Request,
    keyword: str = "",
    db: Session = Depends(get_db),
):
    """
    Trang chủ:
    - Hiển thị danh sách phim.
    - Tìm kiếm phim theo từ khóa.
    - Lưu lịch sử tìm kiếm.
    """

    if keyword.strip():

        cleaned_keyword = keyword.strip()

        # Lưu lịch sử tìm kiếm
        search_record = SearchHistory(
            user_id=None,
            keyword=cleaned_keyword,
        )

        db.add(search_record)
        db.commit()

        # Thực hiện tìm kiếm phim
        results = queries.search_movies(
            db,
            cleaned_keyword,
            limit=30,
        )

    else:
        results = queries.get_all_movies(db)

    movies = [
        movie_to_dict(movie)
        for movie in results
    ]

    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "movies": movies,
            "keyword": keyword,
        },
    )


# =========================================================
# 5. TRANG THỂ LOẠI
# =========================================================

@app.get("/genres", response_class=HTMLResponse)
def genres_page(
    request: Request,
    genre: str = "",
    db: Session = Depends(get_db),
):
    """
    Hiển thị danh sách thể loại và phim theo thể loại.
    """

    all_movies = get_movie_catalog(db)

    genre_statistics = get_genre_statistics(
        all_movies
    )

    if genre:
        filtered_movies = [
            movie
            for movie in all_movies
            if genre in (movie.genres or "").split("|")
        ]
    else:
        filtered_movies = all_movies

    filtered_movies.sort(
        key=lambda movie: (
            movie.average_rating or 0,
            movie.rating_count or 0,
        ),
        reverse=True,
    )

    movies = [
        movie_to_dict(movie)
        for movie in filtered_movies
    ]

    return templates.TemplateResponse(
        "genres.html",
        {
            "request": request,
            "movies": movies,
            "genres": genre_statistics,
            "genre_counts": dict(genre_statistics),
            "selected_genre": genre,
        },
    )


# =========================================================
# 6. TRANG PHIM NỔI BẬT
# =========================================================

@app.get("/featured", response_class=HTMLResponse)
def featured_page(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Hiển thị những bộ phim nổi bật
    dựa trên điểm đánh giá và số lượt đánh giá.
    """

    movies = get_movie_catalog(db)

    movies.sort(
        key=lambda movie: (
            movie.average_rating or 0,
            movie.rating_count or 0,
        ),
        reverse=True,
    )

    featured_movies = [
        movie_to_dict(movie)
        for movie in movies[:30]
    ]

    return templates.TemplateResponse(
        "featured.html",
        {
            "request": request,
            "movies": featured_movies,
        },
    )


# =========================================================
# 7. TRANG PHIM ĐƯỢC GỢI Ý
# =========================================================

@app.get("/suggested", response_class=HTMLResponse)
def suggested_page(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Hiển thị những bộ phim thường xuyên
    xuất hiện trong danh sách gợi ý.
    """

    suggestion_counts = (
        db.query(
            MovieSimilarity.similar_movie_id,
            func.count(MovieSimilarity.id).label(
                "suggestion_count"
            ),
        )
        .group_by(MovieSimilarity.similar_movie_id)
        .order_by(
            func.count(MovieSimilarity.id).desc()
        )
        .limit(30)
        .all()
    )

    movie_ids = [
        item.similar_movie_id
        for item in suggestion_counts
    ]

    if movie_ids:
        movies_from_db = (
            db.query(Movie)
            .filter(Movie.movie_id.in_(movie_ids))
            .all()
        )

        movie_lookup = {
            movie.movie_id: movie
            for movie in movies_from_db
        }

        movies = [
            movie_to_dict(movie_lookup[movie_id])
            for movie_id in movie_ids
            if movie_id in movie_lookup
        ]

    else:
        movies = []

    return templates.TemplateResponse(
        "suggested.html",
        {
            "request": request,
            "movies": movies,
        },
    )


# =========================================================
# 8. TRANG GIỚI THIỆU
# =========================================================

@app.get("/about", response_class=HTMLResponse)
def about_page(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Trang giới thiệu MovieMatch và thống kê dữ liệu.
    """

    movie_count = (
        db.query(func.count(Movie.movie_id))
        .scalar()
    )

    similarity_count = (
        db.query(func.count(MovieSimilarity.id))
        .scalar()
    )

    all_movies = get_movie_catalog(db)

    genre_statistics = get_genre_statistics(
        all_movies
    )

    return templates.TemplateResponse(
        "about.html",
        {
            "request": request,
            "movie_count": movie_count,
            "similarity_count": similarity_count,
            "genre_count": len(genre_statistics),
        },
    )


# =========================================================
# 9. TRANG CHI TIẾT VÀ GỢI Ý PHIM
# =========================================================

@app.get(
    "/recommendations/{movie_id}",
    response_class=HTMLResponse,
)
def recommendations_page(
    movie_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Hiển thị thông tin chi tiết của một bộ phim
    và danh sách phim tương tự.

    Đồng thời lưu lịch sử xem chi tiết phim.
    """

    movie = (
        db.query(Movie)
        .filter(Movie.movie_id == movie_id)
        .first()
    )

    if movie is None:
        raise HTTPException(
            status_code=404,
            detail="Không tìm thấy phim",
        )

    # Lưu lịch sử xem chi tiết phim
    view_record = MovieViewHistory(
        user_id=None,
        movie_id=movie_id,
    )

    db.add(view_record)
    db.commit()

    # Lấy danh sách phim tương tự
    recommendations = queries.get_recommendations(
        db,
        movie_id,
    )

    selected_movie = movie_to_dict(movie)

    recommended_movies = [
        (
            movie_to_dict(item[0]),
            item[1],
            item[2],
        )
        for item in recommendations
    ]

    return templates.TemplateResponse(
        "recommendations.html",
        {
            "request": request,
            "movie": selected_movie,
            "recommendations": recommended_movies,
        },
    )


# =========================================================
# 10. API TÌM KIẾM PHIM
# =========================================================

@app.get("/api/movies")
def api_search_movies(
    q: str = Query(default=""),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """
    API tìm kiếm phim.
    """

    if q.strip():
        results = queries.search_movies(
            db,
            q.strip(),
            limit=limit,
        )
    else:
        results = queries.get_all_movies(db)

    return {
        "count": len(results),
        "movies": [
            movie_to_dict(movie)
            for movie in results[:limit]
        ],
    }


# =========================================================
# 11. API GỢI Ý PHIM TƯƠNG TỰ
# =========================================================

@app.get("/api/movies/{movie_id}/similar")
def api_similar_movies(
    movie_id: int,
    db: Session = Depends(get_db),
):
    """
    API lấy danh sách phim tương tự.
    """

    movie = (
        db.query(Movie)
        .filter(Movie.movie_id == movie_id)
        .first()
    )

    if movie is None:
        raise HTTPException(
            status_code=404,
            detail="Không tìm thấy phim",
        )

    recommendations = queries.get_recommendations(
        db,
        movie_id,
    )

    return {
        "movie": movie_to_dict(movie),
        "recommendations": [
            {
                "movie": movie_to_dict(item[0]),
                "similarity": item[1],
            }
            for item in recommendations
        ],
    }
