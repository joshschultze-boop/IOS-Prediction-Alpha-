"""Hashing the site password. (No Streamlit here, so tools/make_password_hash.py can use it too.)

The site never stores the password itself, only a salted scrypt hash of it, kept in the app's secrets
(never in GitHub). Someone who sees the hash still can't sign in with it or work the password out from it,
as long as the password is long and not a common one.

Format: scrypt$<n>$<r>$<p>$<salt, base64>$<hash, base64>
"""

import base64
import hashlib
import hmac
import os

N, R, P = 2**14, 8, 1          # scrypt cost settings: about 16 MB of memory and a few hundredths of a second per check
MINIMUM_LENGTH = 12


def make_hash(password):
    salt = os.urandom(16)
    digest = _scrypt(password, salt, N, R, P, 32)
    return "$".join(["scrypt", str(N), str(R), str(P), _base64(salt), _base64(digest)])


def matches(password, stored_hash):
    """True if the password is the one the stored hash was made from. Takes the same time whether or not it matches."""
    try:
        scheme, n, r, p, salt, digest = stored_hash.strip().split("$")
        n, r, p = int(n), int(r), int(p)
        if scheme != "scrypt" or n > 2**20 or r > 32 or p > 16:
            return False
        expected = base64.b64decode(digest)
        actual = _scrypt(password, base64.b64decode(salt), n, r, p, len(expected))
    except (ValueError, TypeError, AttributeError):
        return False
    return hmac.compare_digest(actual, expected)


def _scrypt(password, salt, n, r, p, length):
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=256 * 1024 * 1024, dklen=length)


def _base64(data):
    return base64.b64encode(data).decode("ascii")
