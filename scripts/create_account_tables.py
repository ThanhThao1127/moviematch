
from app.database import Base, engine

# Import toàn bộ model để SQLAlchemy nhận diện các bảng
from app.models import (
    User,
    Movie,
    MovieSimilarity,
    SearchHistory,
    MovieViewHistory,
)


def create_account_tables():
    print("Đang kiểm tra cấu trúc database...")

    # Chỉ tạo các bảng chưa tồn tại
    Base.metadata.create_all(bind=engine)

    print("Hoàn tất kiểm tra và tạo bảng!")
    print("Bảng users đã sẵn sàng nếu chưa tồn tại.")


if __name__ == "__main__":
    create_account_tables()
