"""Share the application's backend, transaction context and migration lock."""

# An explicit override is supported for isolated storage contract tests.
_db_mod = None


def db_module():
    if _db_mod is not None:
        return _db_mod
    from models import db

    return db


def init_db():
    return db_module().init_db()


def get_cursor():
    return db_module().get_cursor()
