/* ================= SSO SHARED CLIENT (da2 / da3 / da4) ================= */
const SSO_BASE_URL = "http://127.0.0.1:8010";
const APP_ID = "da4";

const SSO_KEYS = {
    token: "sso_token",
    userId: "sso_user_id",
    username: "sso_username",
    role: "sso_role",
};

function getSsoToken() {
    return localStorage.getItem(SSO_KEYS.token) || "";
}

function setSsoToken(token) {
    if (token) {
        localStorage.setItem(SSO_KEYS.token, token);
    }
}

function clearSsoSession() {
    localStorage.removeItem(SSO_KEYS.token);
    localStorage.removeItem(SSO_KEYS.userId);
    localStorage.removeItem(SSO_KEYS.username);
    localStorage.removeItem(SSO_KEYS.role);
}

function buildAuthHeaders(extraHeaders = {}) {
    const headers = { ...extraHeaders };
    const token = getSsoToken();
    if (token && !headers["Authorization"] && !headers["X-API-Key"]) {
        headers["Authorization"] = `Bearer ${token}`;
    }
    return headers;
}

function loginWithSso() {
    const cleanReturnUrl = `${window.location.origin}${window.location.pathname}`;
    const redirectUri = encodeURIComponent(cleanReturnUrl);
    window.location.href = `${SSO_BASE_URL}/?redirect_uri=${redirectUri}&app_id=${APP_ID}`;
}

function logoutSso(onAfterLogout) {
    clearSsoSession();
    renderSsoUserUI();
    if (typeof onAfterLogout === "function") {
        onAfterLogout();
    }
}

function renderSsoUserUI() {
    const displayName = localStorage.getItem(SSO_KEYS.username) || "Khách";
    const isLoggedIn = Boolean(getSsoToken());

    document.querySelectorAll("[data-sso-username]").forEach((el) => {
        el.textContent = displayName;
    });
    document.querySelectorAll("[data-sso-login-btn]").forEach((el) => {
        el.style.display = isLoggedIn ? "none" : "";
    });
    document.querySelectorAll("[data-sso-logout-btn]").forEach((el) => {
        el.style.display = isLoggedIn ? "" : "none";
    });
}

async function initSsoSession() {
    const url = new URL(window.location.href);
    const urlToken = url.searchParams.get("sso_token");

    if (urlToken) {
        setSsoToken(urlToken);
        url.searchParams.delete("sso_token");
        window.history.replaceState({}, "", url.toString());
    }

    const token = getSsoToken();
    if (!token) {
        renderSsoUserUI();
        return { authenticated: false, user: null };
    }

    try {
        const res = await fetch(`${SSO_BASE_URL}/api/auth/me`, {
            headers: { Authorization: `Bearer ${token}` },
        });

        if (!res.ok) {
            if (res.status === 401) {
                clearSsoSession();
            }
            renderSsoUserUI();
            return { authenticated: false, user: null };
        }

        const data = await res.json();
        const me = data.user || data;
        const uname = me.full_name || me.name || me.username || "Tài khoản SSO";

        localStorage.setItem(SSO_KEYS.userId, String(me.id ?? me.user_id ?? ""));
        localStorage.setItem(SSO_KEYS.username, uname);
        localStorage.setItem(SSO_KEYS.role, me.role || "user");

        renderSsoUserUI();
        return { authenticated: true, user: me };
    } catch (err) {
        console.warn("Không gọi được /api/auth/me từ SSO:", err);
        renderSsoUserUI();
        return { authenticated: true, user: null };
    }
}