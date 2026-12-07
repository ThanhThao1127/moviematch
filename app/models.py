
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    ForeignKey,
    Index,
    UniqueConstraint,
    CheckConstraint,
    DateTime,
)
from sqlalchemy.sql import func

from app.database import Base


class User(Base):
    __tablename__ = "users"

    user_id = Column(Integer, primary_key=True, autoincrement=True)

    full_name = Column(String(100), nullable=False)

    email = Column(String(255), nullable=False, unique=True, index=True)

    # Chỉ lưu mật khẩu đã mã hóa (password hash)
    password_hash = Column(String(255), nullable=False)

    # Dùng hỗ trợ khôi phục mật khẩu khi không sử dụng email
    security_question = Column(String(255), nullable=False)
    security_answer_hash = Column(String(255), nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class Movie(Base):
    __tablename__ = "movies"

    movie_id = Column(Integer, primary_key=True)
    title = Column(String(500), nullable=False)
    genres = Column(String(500))
    average_rating = Column(Float, nullable=False, default=0)
    rating_count = Column(Integer, nullable=False, default=0)


class MovieSimilarity(Base):
    __tablename__ = "movie_similarities"

    id = Column(Integer, primary_key=True, autoincrement=True)

    movie_id = Column(
        Integer,
        ForeignKey("movies.movie_id"),
        nullable=False,
    )

    similar_movie_id = Column(
        Integer,
        ForeignKey("movies.movie_id"),
        nullable=False,
    )

    similarity = Column(Float, nullable=False)
    common_raters = Column(Integer, nullable=False, default=0)
    rank = Column(Integer, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "movie_id",
            "similar_movie_id",
            name="uq_movie_similarity",
        ),
        CheckConstraint(
            "movie_id <> similar_movie_id",
            name="chk_different_movies",
        ),
        CheckConstraint(
            "rank BETWEEN 1 AND 20",
            name="chk_similarity_rank",
        ),
        Index("idx_movie_similarity_movie", "movie_id"),
        Index("idx_movie_similarity_score", "movie_id", "similarity"),
    )


class SearchHistory(Base):
    __tablename__ = "search_history"

    id = Column(Integer, primary_key=True, autoincrement=True)

    user_id = Column(
        Integer,
        ForeignKey("users.user_id"),
        nullable=True,
        index=True,
    )

    keyword = Column(String(500), nullable=False)

    searched_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        Index("idx_search_history_user_time", "user_id", "searched_at"),
    )


class MovieViewHistory(Base):
    __tablename__ = "movie_view_history"

    id = Column(Integer, primary_key=True, autoincrement=True)

    user_id = Column(
        Integer,
        ForeignKey("users.user_id"),
        nullable=True,
        index=True,
    )

    movie_id = Column(
        Integer,
        ForeignKey("movies.movie_id"),
        nullable=False,
    )

    viewed_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        Index("idx_movie_view_user_time", "user_id", "viewed_at"),
        Index("idx_movie_view_movie", "movie_id"),
    )
