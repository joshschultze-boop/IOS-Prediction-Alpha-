"""The password gate. app.py calls require_password() before it shows anything else.

The password's hash comes from the app's secrets: a line  password_hash = "scrypt$..."  made with
tools/make_password_hash.py. On Streamlit Community Cloud it goes in the app's Settings → Secrets; on your
computer, in .streamlit/secrets.toml (which .gitignore keeps out of GitHub).

Until the right password is entered, the script stops at the sign-in form, so nothing else (the form, the
models, the predictions) is ever sent to the browser. Changing the hash in the secrets signs everyone out.
Wrong passwords are slowed down: each session gets ATTEMPTS_PER_SESSION tries, every wrong one waits a
little longer, and if there are many wrong passwords across all visitors, sign-in pauses for a few minutes.
"""

import os
import threading
import time
from collections import deque

import streamlit as st

from password_hash import matches

ATTEMPTS_PER_SESSION = 5
SITE_WIDE_LIMIT = 30            # wrong passwords, across all visitors, within SITE_WIDE_WINDOW...
SITE_WIDE_WINDOW = 10 * 60      # ...seconds
PAUSE = 5 * 60                  # pauses sign-in for this many seconds

# Shared by every visitor's session (one server process).
_lock = threading.Lock()
_recent_failures = deque()
_paused_until = [0.0]


def _stored_hash():
    try:
        value = st.secrets.get("password_hash")
    except Exception:            # no secrets file at all
        value = None
    value = value or os.environ.get("PASSWORD_HASH")
    return value.strip() if value else None


def require_password(title):
    """Stop the page at a sign-in form unless this session has signed in with the current password."""
    stored = _stored_hash()
    if not stored:
        st.title(title)
        st.error("This site isn't set up yet: it has no password. Site owner: add password_hash to the app's "
                 "secrets (see README.md).")
        st.stop()

    if st.session_state.get("signed_in_with") == stored:
        return

    st.title(title)
    st.write("This site is private. Enter the password to continue.")
    with st.columns([2, 3])[0]:
        _sign_in_form(stored)
    st.stop()


def sign_out_button():
    if st.button("Sign out"):
        st.session_state.clear()
        st.rerun()


def _sign_in_form(stored):
    failed = st.session_state.get("failed_attempts", 0)
    if failed >= ATTEMPTS_PER_SESSION:
        st.error("Too many wrong passwords. Close this tab and try again later.")
        return
    if time.time() < _paused_until[0]:
        st.error("Sign-in is paused for a few minutes because of many wrong passwords. Try again later.")
        return

    with st.form("sign_in"):
        password = st.text_input("Password", type="password", autocomplete="current-password")
        submitted = st.form_submit_button("Sign in", type="primary")
    if not submitted or not password:
        return

    if matches(password, stored):
        st.session_state.pop("failed_attempts", None)
        st.session_state["signed_in_with"] = stored   # kept on the server, never sent to the browser
        st.rerun()

    st.session_state["failed_attempts"] = failed + 1
    _record_failure()
    time.sleep(1 + 2 * failed)    # each wrong password in a session waits longer: 1, 3, 5, 7, 9 seconds
    st.error("Wrong password.")


def _record_failure():
    now = time.time()
    with _lock:
        _recent_failures.append(now)
        while _recent_failures and _recent_failures[0] < now - SITE_WIDE_WINDOW:
            _recent_failures.popleft()
        if len(_recent_failures) >= SITE_WIDE_LIMIT:
            _paused_until[0] = now + PAUSE
            _recent_failures.clear()
