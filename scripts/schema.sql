
CREATE TABLE IF NOT EXISTS movies (
    movie_id INTEGER PRIMARY KEY,
    title VARCHAR(500) NOT NULL,
    genres VARCHAR(500),
    average_rating DOUBLE PRECISION NOT NULL DEFAULT 0,
    rating_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS movie_similarities (
    id BIGSERIAL PRIMARY KEY,
    movie_id INTEGER NOT NULL
        REFERENCES movies(movie_id) ON DELETE CASCADE,
    similar_movie_id INTEGER NOT NULL
        REFERENCES movies(movie_id) ON DELETE CASCADE,
    similarity DOUBLE PRECISION NOT NULL,
    common_raters INTEGER NOT NULL DEFAULT 0,
    rank INTEGER NOT NULL,
    CONSTRAINT uq_movie_similarity
        UNIQUE (movie_id, similar_movie_id),
    CONSTRAINT chk_different_movies
        CHECK (movie_id <> similar_movie_id),
    CONSTRAINT chk_similarity_rank
        CHECK (rank BETWEEN 1 AND 20)
);

CREATE INDEX IF NOT EXISTS idx_movie_similarity_movie
ON movie_similarities(movie_id);

CREATE INDEX IF NOT EXISTS idx_movie_similarity_score
ON movie_similarities(movie_id, similarity DESC);

CREATE INDEX IF NOT EXISTS idx_movie_title
ON movies(title);
