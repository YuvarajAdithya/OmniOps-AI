from datetime import datetime, timedelta, timezone
import jwt
from pwdlib import PasswordHash

passwords = PasswordHash.recommended()
# Equal-cost verification even when an email does not exist.
DUMMY_HASH = passwords.hash("not-a-real-password")


def token_for(user, settings):
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": user.id, "iat": now, "exp": now + timedelta(minutes=settings.token_minutes),
                       "iss": "omniops", "aud": "omniops-api"}, settings.jwt_secret, algorithm="HS256")


def decode_token(token, settings):
    return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"], audience="omniops-api",
                      issuer="omniops", options={"require": ["sub", "exp", "iat"]})["sub"]
