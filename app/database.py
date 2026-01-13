"""Moduł konfiguracji połączenia z bazą danych SQLAlchemy."""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

SQLALCHEMY_DATABASE_URL = "sqlite:///./db.db"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False}
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """
    Zarządza cyklem życia sesji bazy danych dla żądań API.

    Yields:
        Session: Aktywna sesja bazy danych.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()