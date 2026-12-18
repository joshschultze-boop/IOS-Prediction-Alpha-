"""Make the password_hash line for the site's secrets.

    python tools/make_password_hash.py

Type a new password (at least 12 characters; three or four unrelated words is easy to remember and hard to
guess), or just press Enter to have a strong one made for you. Then paste the line it prints into the app's
secrets. The password itself isn't saved anywhere, so keep it in a password manager.
"""

import getpass
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from password_hash import MINIMUM_LENGTH, make_hash  # noqa: E402


def main():
    password = getpass.getpass("New site password (or press Enter to make one): ")
    if not password:
        password = secrets.token_urlsafe(15)
        print(f"\nYour new password: {password}\nSave it in a password manager now. It isn't stored anywhere else.")
    else:
        if len(password) < MINIMUM_LENGTH:
            sys.exit(f"Use at least {MINIMUM_LENGTH} characters.")
        if getpass.getpass("Type it again: ") != password:
            sys.exit("The two passwords don't match.")

    print("\nPaste this line into the app's secrets (Streamlit Community Cloud: your app > Settings > Secrets;")
    print("on your computer: .streamlit/secrets.toml):\n")
    print(f'password_hash = "{make_hash(password)}"\n')


if __name__ == "__main__":
    main()
