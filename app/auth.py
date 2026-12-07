
from pathlib import Path

from fastapi import APIRouter, Depends, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from passlib.context import CryptContext

from app.database import get_db
from app.models import User


# =========================================================
# 1. CẤU HÌNH ROUTER VÀ MÃ HÓA
# =========================================================

router = APIRouter()

BASE_DIR = Path(__file__).resolve().parent

templates = Jinja2Templates(
    directory=BASE_DIR / "templates"
)

pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
)


# =========================================================
# 2. HÀM HỖ TRỢ
# =========================================================

def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(
    plain_password: str,
    hashed_password: str,
) -> bool:
    return pwd_context.verify(
        plain_password,
        hashed_password,
    )


def normalize_answer(answer: str) -> str:
    return " ".join(answer.strip().lower().split())


def get_current_user(
    request: Request,
    db: Session,
):
    user_id = request.session.get("user_id")

    if not user_id:
        return None

    user = (
        db.query(User)
        .filter(User.user_id == user_id)
        .first()
    )

    if user is None:
        request.session.clear()

    return user


def render_page(
    request: Request,
    template_name: str,
    **context,
):
    return templates.TemplateResponse(
        template_name,
        {
            "request": request,
            **context,
        },
    )


def valid_password(password: str) -> bool:
    return (
        len(password) >= 8
        and len(password.encode("utf-8")) <= 72
    )


# =========================================================
# 3. TRANG TÀI KHOẢN
# =========================================================

@router.get("/account", response_class=HTMLResponse)
def account_page(
    request: Request,
    db: Session = Depends(get_db),
):
    current_user = get_current_user(request, db)

    return render_page(
        request,
        "account.html",
        current_user=current_user,
    )


# =========================================================
# 4. ĐĂNG KÝ
# =========================================================

@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    return render_page(
        request,
        "register.html",
    )


@router.post("/register", response_class=HTMLResponse)
def register(
    request: Request,
    full_name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
    security_question: str = Form(...),
    security_answer: str = Form(...),
    db: Session = Depends(get_db),
):
    full_name = full_name.strip()
    email = email.strip().lower()
    security_answer = normalize_answer(security_answer)

    allowed_questions = {
        "Tên người bạn thân nhất của bạn là gì?",
        "Bạn sinh ra ở thành phố nào?",
        "Tên trường học đầu tiên của bạn là gì?",
    }

    if not full_name or not email or not security_answer:
        return render_page(
            request,
            "register.html",
            error="Vui lòng nhập đầy đủ thông tin.",
        )

    if len(full_name) > 100 or len(email) > 255:
        return render_page(
            request,
            "register.html",
            error="Thông tin nhập vào quá dài.",
        )

    if security_question not in allowed_questions:
        return render_page(
            request,
            "register.html",
            error="Vui lòng chọn câu hỏi bảo mật hợp lệ.",
        )

    if not valid_password(password):
        return render_page(
            request,
            "register.html",
            error="Mật khẩu phải có ít nhất 8 ký tự và không vượt quá 72 byte.",
        )

    if password != confirm_password:
        return render_page(
            request,
            "register.html",
            error="Mật khẩu xác nhận không khớp.",
        )

    existing_user = (
        db.query(User)
        .filter(User.email == email)
        .first()
    )

    if existing_user:
        return render_page(
            request,
            "register.html",
            error="Email này đã được sử dụng.",
        )

    new_user = User(
        full_name=full_name,
        email=email,
        password_hash=hash_password(password),
        security_question=security_question,
        security_answer_hash=hash_password(security_answer),
    )

    try:
        db.add(new_user)
        db.commit()
        db.refresh(new_user)

    except IntegrityError:
        db.rollback()

        return render_page(
            request,
            "register.html",
            error="Email này đã được sử dụng.",
        )

    request.session.clear()
    request.session["user_id"] = new_user.user_id

    return RedirectResponse(
        url="/account",
        status_code=303,
    )


# =========================================================
# 5. ĐĂNG NHẬP
# =========================================================

@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return render_page(
        request,
        "login.html",
    )


@router.post("/login", response_class=HTMLResponse)
def login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    email = email.strip().lower()

    user = (
        db.query(User)
        .filter(User.email == email)
        .first()
    )

    if (
        user is None
        or not verify_password(
            password,
            user.password_hash,
        )
    ):
        return render_page(
            request,
            "login.html",
            error="Email hoặc mật khẩu không chính xác.",
        )

    request.session.clear()
    request.session["user_id"] = user.user_id

    return RedirectResponse(
        url="/account",
        status_code=303,
    )


# =========================================================
# 6. ĐĂNG XUẤT
# =========================================================

@router.post("/logout")
def logout(request: Request):
    request.session.clear()

    return RedirectResponse(
        url="/",
        status_code=303,
    )


# =========================================================
# 7. ĐỔI MẬT KHẨU
# =========================================================

@router.get(
    "/change-password",
    response_class=HTMLResponse,
)
def change_password_page(
    request: Request,
    db: Session = Depends(get_db),
):
    current_user = get_current_user(request, db)

    if current_user is None:
        return RedirectResponse(
            url="/login",
            status_code=303,
        )

    return render_page(
        request,
        "change_password.html",
        current_user=current_user,
    )


@router.post(
    "/change-password",
    response_class=HTMLResponse,
)
def change_password(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db),
):
    current_user = get_current_user(request, db)

    if current_user is None:
        return RedirectResponse(
            url="/login",
            status_code=303,
        )

    if not verify_password(
        current_password,
        current_user.password_hash,
    ):
        return render_page(
            request,
            "change_password.html",
            error="Mật khẩu hiện tại không chính xác.",
        )

    if not valid_password(new_password):
        return render_page(
            request,
            "change_password.html",
            error="Mật khẩu mới phải có ít nhất 8 ký tự và không vượt quá 72 byte.",
        )

    if new_password != confirm_password:
        return render_page(
            request,
            "change_password.html",
            error="Mật khẩu xác nhận không khớp.",
        )

    if new_password == current_password:
        return render_page(
            request,
            "change_password.html",
            error="Mật khẩu mới phải khác mật khẩu hiện tại.",
        )

    current_user.password_hash = hash_password(new_password)

    db.commit()

    return render_page(
        request,
        "change_password.html",
        message="Đổi mật khẩu thành công!",
    )


# =========================================================
# 8. QUÊN MẬT KHẨU
# =========================================================

@router.get(
    "/forgot-password",
    response_class=HTMLResponse,
)
def forgot_password_page(request: Request):
    return render_page(
        request,
        "forgot_password.html",
    )


@router.post(
    "/forgot-password",
    response_class=HTMLResponse,
)
def forgot_password(
    request: Request,
    email: str = Form(...),
    security_question: str = Form(...),
    security_answer: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db),
):
    email = email.strip().lower()
    security_answer = normalize_answer(security_answer)

    user = (
        db.query(User)
        .filter(User.email == email)
        .first()
    )

    if (
        user is None
        or user.security_question != security_question
        or not verify_password(
            security_answer,
            user.security_answer_hash,
        )
    ):
        return render_page(
            request,
            "forgot_password.html",
            error="Thông tin tài khoản hoặc câu trả lời bảo mật không chính xác.",
        )

    if not valid_password(new_password):
        return render_page(
            request,
            "forgot_password.html",
            error="Mật khẩu mới phải có ít nhất 8 ký tự và không vượt quá 72 byte.",
        )

    if new_password != confirm_password:
        return render_page(
            request,
            "forgot_password.html",
            error="Mật khẩu xác nhận không khớp.",
        )

    user.password_hash = hash_password(new_password)

    db.commit()

    return render_page(
        request,
        "forgot_password.html",
        message="Đặt lại mật khẩu thành công! Bạn có thể đăng nhập bằng mật khẩu mới.",
    )
