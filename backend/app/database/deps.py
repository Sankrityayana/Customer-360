from functools import lru_cache

from app.core.settings import get_settings
from app.database.session import make_session_factory


@lru_cache
def session_factory_for(url: str):
    return make_session_factory(url)


def get_session():
    factory = session_factory_for(get_settings().database_url)
    with factory() as session:
        yield session
