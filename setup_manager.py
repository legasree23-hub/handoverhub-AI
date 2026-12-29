"""Run privately in your terminal once before starting a fresh portal."""
from getpass import getpass
import sqlite3
from app import app, create_manager, query
from security import valid_password


def main():
    with app.app_context():
        if query("SELECT 1 FROM users WHERE role='manager'", one=True):
            print("A manager account already exists. Sign in with your chosen credentials.")
            return
        print("HandoverHub | First-time manager setup (no default login)")
        name = input("Manager full name: ")
        username = input("Manager username: ")
        password = getpass("Choose password (12+ characters): ")
        confirm = getpass("Confirm password: ")
        if password != confirm or not valid_password(password):
            print("Passwords must match and be 12–128 characters, not a common password. Run setup again.")
            return
        try:
            create_manager(name, username, password)
        except (ValueError, sqlite3.IntegrityError) as exc:
            print("Could not create manager:", exc)
        else:
            print("Manager created. Start app.py and sign in with your chosen credentials.")


if __name__ == "__main__":
    main()
