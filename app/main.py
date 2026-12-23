import os
import sys
from pathlib import Path

from dotenv import load_dotenv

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

from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db, SessionLocal, Base, engine
from app.models import (
    Movie,
    MovieSimilarity,
    SearchHistory,
    MovieViewHistory,
    User,
)
from app import queries
from app.auth import router as auth_router


# =========================================================
# 1. CẤU HÌNH ỨNG DỤNG
# =========================================================

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sso_guard import verify_da4

load_dotenv(PROJECT_ROOT / ".env")

SECRET_KEY = os.getenv("SECRET_KEY")

if not SECRET_KEY:
    raise RuntimeError(
        "Chưa cấu hình SECRET_KEY trong file .env"
    )


app = FastAPI(
    title="MovieMatch",
    description="Nền tảng khám phá và gợi ý phim",
    version="1.0.0",
)

# =========================================================
# KHỞI TẠO CÁC BẢNG DATABASE CÒN THIẾU
# =========================================================

@app.on_event("startup")
def create_database_tables():
    try:
        Base.metadata.create_all(bind=engine)
    except Exception as exc:
        print("Lỗi khởi tạo bảng DB MovieMatch:", exc)


# =========================================================
# 2. MIDDLEWARE QUẢN LÝ NGƯỜI DÙNG
# =========================================================

class LoadCurrentUserMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next):
        request.state.current_user = None

        user_id = request.session.get("user_id")

        if user_id:
            db = SessionLocal()

            try:
                request.state.current_user = (
                    db.query(User)
                    .filter(User.user_id == user_id)
                    .first()
                )

                if request.state.current_user is None:
                    request.session.clear()

            except Exception as exc:
                print("Lỗi đọc user từ DB:", exc)

            finally:
                db.close()

        response = await call_next(request)

        return response


app.add_middleware(LoadCurrentUserMiddleware)
app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET_KEY,
    same_site="lax",
    https_only=False,
)


# =========================================================
# 3. STATIC FILES VÀ AUTHENTICATION
# =========================================================

app.mount(
    "/static",
    StaticFiles(directory=BASE_DIR / "static"),
    name="static",
)

app.include_router(auth_router)


# =========================================================
# 4. TEMPLATE VÀ THÔNG TIN NGƯỜI DÙNG
# =========================================================

def inject_current_user(request: Request):
    current_user = getattr(
        request.state,
        "current_user",
        None,
    )
    return {
        "current_user": current_user,
        "guest_mode": current_user is None,
    }


templates = Jinja2Templates(
    directory=BASE_DIR / "templates",
    context_processors=[inject_current_user],
)


# =========================================================
# 5. HÀM HỖ TRỢ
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
# 6. HEALTH CHECK
# =========================================================

@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    """
    Kiểm tra trạng thái hoạt động của MovieMatch.
    """

    try:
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
    except Exception as exc:
        return {
            "status": "degraded",
            "service": "MovieMatch",
            "db_error": str(exc),
        }


# =========================================================
# 7. TRANG KHÁM PHÁ
# =========================================================

@app.get("/", response_class=HTMLResponse)
def home(
    request: Request,
    keyword: str = "",
    db: Session = Depends(get_db),
):
    if keyword.strip():
        cleaned_keyword = keyword.strip()
        user_id = request.session.get("user_id")

        if user_id is not None:
            try:
                search_record = SearchHistory(
                    user_id=user_id,
                    keyword=cleaned_keyword,
                )
                db.add(search_record)
                db.commit()
            except Exception as exc:
                db.rollback()
                print("Lỗi lưu SearchHistory:", exc)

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
# 8. TRANG THỂ LOẠI
# =========================================================

@app.get("/genres", response_class=HTMLResponse)
def genres_page(
    request: Request,
    genre: str = "",
    db: Session = Depends(get_db),
):
    all_movies = get_movie_catalog(db)
    genre_statistics = get_genre_statistics(all_movies)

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
# 9. TRANG PHIM NỔI BẬT
# =========================================================

@app.get("/featured", response_class=HTMLResponse)
def featured_page(
    request: Request,
    db: Session = Depends(get_db),
):
    movies = get_movie_catalog(db)

    top_rated_movies = sorted(
        movies,
        key=lambda movie: (
            movie.average_rating or 0,
            movie.rating_count or 0,
        ),
        reverse=True,
    )[:12]

    most_reviewed_movies = sorted(
        movies,
        key=lambda movie: (
            movie.rating_count or 0,
            movie.average_rating or 0,
        ),
        reverse=True,
    )[:12]

    return templates.TemplateResponse(
        "featured.html",
        {
            "request": request,
            "featured_movies": [
                movie_to_dict(movie)
                for movie in top_rated_movies
            ],
            "popular_movies": [
                movie_to_dict(movie)
                for movie in most_reviewed_movies
            ],
        },
    )


# =========================================================
# 10. TRANG PHIM ĐƯỢC GỢI Ý
# =========================================================

@app.get("/suggested", response_class=HTMLResponse)
def suggested_page(
    request: Request,
    db: Session = Depends(get_db),
):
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

    total_suggestions = (
        db.query(func.count(MovieSimilarity.id))
        .scalar()
    )

    return templates.TemplateResponse(
        "suggested.html",
        {
            "request": request,
            "movies": movies,
            "total_suggestions": total_suggestions,
        },
    )


# =========================================================
# 11. TRANG GIỚI THIỆU
# =========================================================

@app.get("/about", response_class=HTMLResponse)
def about_page(
    request: Request,
    db: Session = Depends(get_db),
):
    movie_count = (
        db.query(func.count(Movie.movie_id))
        .scalar()
    )

    similarity_count = (
        db.query(func.count(MovieSimilarity.id))
        .scalar()
    )

    all_movies = get_movie_catalog(db)
    genre_statistics = get_genre_statistics(all_movies)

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
# 12. TRANG CHI TIẾT VÀ GỢI Ý PHIM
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

    user_id = request.session.get("user_id")
    if user_id is not None:
        try:
            view_record = MovieViewHistory(
                user_id=user_id,
                movie_id=movie_id,
            )
            db.add(view_record)
            db.commit()
        except Exception as exc:
            db.rollback()
            print("Lỗi lưu MovieViewHistory:", exc)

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
# 13. API TÌM KIẾM PHIM
# =========================================================

@app.get("/api/movies")
def api_search_movies(
    q: str = Query(default=""),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    if q.strip():
        results = queries.search_movies(
            db,
            q.strip(),
            limit=limit,
        )
    else:
        results = queries.get_all_movies(db)

    return {
        "count": len(results[:limit]),
        "movies": [
            movie_to_dict(movie)
            for movie in results[:limit]
        ],
    }


# =========================================================
# 14. API GỢI Ý PHIM TƯƠNG TỰ (HỖ TRỢ CHẾ ĐỘ KHÁCH + SSO da4)
# =========================================================

@app.get("/api/movies/{movie_id}/similar")
async def api_similar_movies(
    movie_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    API lấy danh sách phim tương tự:
    - Chế độ khách: vẫn trả danh sách gợi ý nhưng không lưu MovieViewHistory.
    - Đã đăng nhập SSO hoặc có session: lưu lịch sử xem/gợi ý vào DB.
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

    sso_user = None
    auth_header = request.headers.get("Authorization") or request.headers.get("X-SSO-Token")
    if auth_header:
        try:
            sso_user = await verify_da4(request)  # type: ignore[arg-type]
        except Exception:
            sso_user = None

    sso_user_id = (
        (sso_user.get("user_id") if isinstance(sso_user, dict) else None)
        or request.session.get("user_id")
    )
    is_guest = sso_user_id is None
    db_saved = False

    if not is_guest:
        try:
            view_record = MovieViewHistory(
                user_id=sso_user_id,
                movie_id=movie_id,
            )
            db.add(view_record)
            db.commit()
            db_saved = True
        except Exception as exc:
            db.rollback()
            print("Lỗi lưu lịch sử gợi ý da4:", exc)

    recommendations = queries.get_recommendations(
        db,
        movie_id,
    )

    return {
        "guest_mode": is_guest,
        "user_id": sso_user_id,
        "username": (
            sso_user.get("username") if isinstance(sso_user, dict) else None
        ) or ("Khách" if is_guest else None),
        "db_saved": db_saved,
        "movie": movie_to_dict(movie),
        "recommendations": [
            {
                "movie": movie_to_dict(item[0]),
                "similarity": item[1],
            }
            for item in recommendations
        ],
    }


@app.post("/api/auth/sso-session")
async def create_sso_session(
    request: Request,
    sso_user: dict = Depends(verify_da4),
):
    uid = sso_user.get("user_id")
    if uid is not None:
        request.session["user_id"] = uid
    return {
        "ok": True,
        "user_id": uid,
        "username": sso_user.get("username"),
        "full_name": sso_user.get("full_name"),
    }