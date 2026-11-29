import hashlib
import secrets
import hmac


ITERATIONS = 600_000


def hash_password(password):

    if not 12 <= len(password) <= 128:
        raise ValueError(
            "Password must contain 12 to 128 characters"
        )

    salt = secrets.token_bytes(32)

    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        ITERATIONS
    )

    return (
        f"pbkdf2_sha256${ITERATIONS}$"
        f"{salt.hex()}${digest.hex()}"
    )


def verify_password(password, encoded):

    if len(password) > 128:
        return False

    try:

        algorithm, rounds, salt, expected = encoded.split("$")

        rounds = int(rounds)

        if algorithm != "pbkdf2_sha256":
            return False

        if not 100_000 <= rounds <= 1_000_000:
            return False

        actual = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt),
            rounds
        )

        return hmac.compare_digest(
            actual.hex(),
            expected
        )

    except (ValueError, TypeError):
        return False
