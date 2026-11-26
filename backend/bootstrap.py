"""Create a local configuration or upgrade a placeholder without rotating existing secrets."""

from pathlib import Path
import re
import secrets

p = Path(__file__).with_name(".env")
s = (p if p.exists() else p.with_name(".env.example")).read_text(encoding="utf-8-sig")
if re.search(r"^JWT_SECRET=(?:CHANGE_ME[^\r\n]*|)\r?$", s, re.M):
    s = re.sub(
        r"^JWT_SECRET=[^\r\n]*",
        lambda _: "JWT_SECRET=" + secrets.token_urlsafe(48),
        s,
        flags=re.M,
    )
if not re.search(r"^JWT_SECRET=", s, re.M):
    s += "\nJWT_SECRET=" + secrets.token_urlsafe(48) + "\n"
if not re.search(r"^EXTRA_FRONTEND_ORIGINS=", s, re.M) and re.search(
    r"^FRONTEND_ORIGIN=http://localhost:5173/?$", s, re.M
):
    s += "\nEXTRA_FRONTEND_ORIGINS=http://127.0.0.1:5173\n"
if not p.exists() or p.read_text(encoding="utf-8-sig") != s:
    p.write_text(s, encoding="utf-8")
    p.chmod(0o600)
