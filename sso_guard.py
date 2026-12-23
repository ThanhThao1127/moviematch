import os
import httpx
from fastapi import Header, HTTPException

SSO_VERIFY_URL = os.getenv("SSO_VERIFY_URL", "http://127.0.0.1:8010/api/auth/verify")
SSO_LOGIN_URL = os.getenv("SSO_LOGIN_URL", "http://127.0.0.1:8010")
SSO_TIMEOUT = float(os.getenv("SSO_TIMEOUT", "4.0"))


def create_sso_dependency(app_id: str):
    """Tạo dependency xác thực riêng cho từng mô-đun: da1, da2, da3, da4."""

    async def _verify(
        authorization: str | None = Header(default=None),
        x_api_key: str | None = Header(default=None),
    ) -> dict:
        token = None
        if authorization and authorization.startswith("Bearer "):
            token = authorization.split(" ", 1)[1].strip()

        api_key = x_api_key.strip() if x_api_key else None

        if not token and not api_key:
            raise HTTPException(
                status_code=401,
                detail={
                    "message": f"Vui lòng đăng nhập SSO hoặc gửi header X-API-Key để dùng {app_id}.",
                    "sso_login_url": SSO_LOGIN_URL,
                },
            )

        try:
            async with httpx.AsyncClient(timeout=SSO_TIMEOUT) as client:
                response = await client.post(
                    SSO_VERIFY_URL,
                    json={
                        "token": token,
                        "api_key": api_key,
                        "app_id": app_id,
                    },
                )
        except httpx.TimeoutException:
            raise HTTPException(
                status_code=503,
                detail="Dịch vụ SSO phản hồi chậm (timeout). Vui lòng thử lại sau.",
            )
        except httpx.RequestError:
            # Chống sập dây chuyền: SSO sập/ngủ đông không làm sập API dự án
            raise HTTPException(
                status_code=503,
                detail="Dịch vụ SSO hiện tạm ngưng. Vui lòng thử lại sau.",
            )

        if response.status_code != 200:
            try:
                err_detail = response.json().get("detail", "Xác thực SSO không hợp lệ.")
            except Exception:
                err_detail = "Xác thực SSO không hợp lệ."
            raise HTTPException(status_code=response.status_code, detail=err_detail)

        return response.json()

    return _verify


# Tạo sẵn 4 dependency dùng cho 4 dự án
verify_da1 = create_sso_dependency("da1")
verify_da2 = create_sso_dependency("da2")
verify_da3 = create_sso_dependency("da3")
verify_da4 = create_sso_dependency("da4")