from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker


def make_engine(url: str):
    # Supabase's free tier caps connections, so the pool stays small and pre-ping avoids
    # handing out a connection the pooler has already dropped.
    options = {"pool_pre_ping": True, "future": True}
    if url.startswith("sqlite"):
        options["connect_args"] = {"check_same_thread": False}
    else:
        options.update({"pool_size": 5, "max_overflow": 2, "pool_recycle": 1800})
    return create_engine(url, **options)


def make_session_factory(url: str):
    return sessionmaker(bind=make_engine(url), class_=Session, expire_on_commit=False)
