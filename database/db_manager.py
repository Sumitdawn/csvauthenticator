import os
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from database.models import Base, UploadRecord
from logger import get_logger

logger = get_logger(__name__)

BASE_DIR = os.path.dirname(__file__)
UPLOAD_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "uploads"))
os.makedirs(UPLOAD_DIR, exist_ok=True)
DEFAULT_DB_PATH = os.path.join(UPLOAD_DIR, "platform_data.db")

DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL:
    engine = create_engine(DATABASE_URL, echo=False)
else:
    engine = create_engine(f"sqlite:///{DEFAULT_DB_PATH}", connect_args={"check_same_thread": False}, echo=False)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def init_db() -> None:
    try:
        Base.metadata.create_all(bind=engine)
        logger.info("Database initialized successfully.")
    except SQLAlchemyError as exc:
        logger.error("Database initialization failed: %s", exc)


def save_upload_history(record: dict) -> None:
    session = SessionLocal()
    try:
        upload_record = UploadRecord(**record)
        session.add(upload_record)
        session.commit()
        logger.info("Saved upload history for %s", record.get("filename"))
    except SQLAlchemyError as exc:
        session.rollback()
        logger.error("Failed to save upload history: %s", exc)
    finally:
        session.close()


def get_upload_history():
    session = SessionLocal()
    try:
        return session.query(UploadRecord).order_by(UploadRecord.created_at.desc()).all()
    except SQLAlchemyError as exc:
        logger.error("Failed to load upload history: %s", exc)
        return []
    finally:
        session.close()
