
import hashlib
import hmac
import re
import secrets
import database

PBKDF2_ITERATIONS = 600_000
LOGIN_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")


def validate_credentials(username, password):
    username = username.strip()
    if not LOGIN_PATTERN.fullmatch(username):
        raise ValueError("Логин должен содержать 3–32 символа: латинские буквы, цифры, точку, дефис или _.")
    if len(password) < 8:
        raise ValueError("Пароль должен содержать минимум 8 символов.")
    if len(password) > 256:
        raise ValueError("Пароль слишком длинный.")
    return username


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password, encoded):
    try:
        algorithm, iterations, salt_hex, digest_hex = encoded.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def register(username, password):
    username = validate_credentials(username, password)
    try:
        return database.create_user(username, hash_password(password))
    except Exception as error:
        if "UNIQUE constraint failed" in str(error):
            raise ValueError("Такой логин уже занят.") from None
        raise


def login(username, password):
    user = database.get_user_by_username(username.strip())
    if not user or not verify_password(password, user["password_hash"]):
        raise ValueError("Неверный логин или пароль.")
    return {"id": user["id"], "username": user["username"]}
