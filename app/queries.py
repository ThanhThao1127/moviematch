
from sqlalchemy.orm import Session

from app.models import Movie, MovieSimilarity


def get_all_movies(db: Session, limit: int = 30):
    return (
        db.query(Movie)
        .order_by(Movie.title)
        .limit(limit)
        .all()
    )


def search_movies(
    db: Session,
    keyword: str,
    limit: int = 30,
):
    return (
        db.query(Movie)
        .filter(Movie.title.ilike(f"%{keyword}%"))
        .order_by(Movie.title)
        .limit(limit)
        .all()
    )


def get_movie(db: Session, movie_id: int):
    return (
        db.query(Movie)
        .filter(Movie.movie_id == movie_id)
        .first()
    )


def get_recommendations(
    db: Session,
    movie_id: int,
    limit: int = 20,
):
    return (
        db.query(
            Movie,
            MovieSimilarity.similarity,
            MovieSimilarity.common_raters,
        )
        .join(
            MovieSimilarity,
            Movie.movie_id == MovieSimilarity.similar_movie_id,
        )
        .filter(
            MovieSimilarity.movie_id == movie_id,
        )
        .order_by(MovieSimilarity.rank.asc())
        .limit(limit)
        .all()
    )
