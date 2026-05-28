import os
from datetime import datetime
from typing import List

from sqlalchemy import Column, DateTime, Integer, String, create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import declarative_base, sessionmaker

from logger import get_logger

logger = get_logger(__name__)

BASE_DIR = os.path.dirname(__file__)
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)
DB_FILE = os.path.join(UPLOAD_DIR, "storage.db")

engine = create_engine(f"sqlite:///{DB_FILE}", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


class UploadHistory(Base):
    __tablename__ = "upload_history"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String, nullable=False)
    upload_time = Column(DateTime, default=datetime.utcnow)
    validation_status = Column(String, nullable=False)
    total_records = Column(Integer, nullable=False, default=0)
    valid_records = Column(Integer, nullable=False, default=0)
    invalid_records = Column(Integer, nullable=False, default=0)
    duplicate_records = Column(Integer, nullable=False, default=0)
    missing_values = Column(Integer, nullable=False, default=0)


class EmployeeRecord(Base):
    __tablename__ = "employee_record"

    id = Column(Integer, primary_key=True, index=True)
    employee_id = Column(Integer, nullable=False)
    employee_name = Column(String, nullable=False)
    department = Column(String, nullable=False)
    email = Column(String, nullable=False)
    phone = Column(String, nullable=False)
    joining_date = Column(String, nullable=False)


def init_db() -> None:
    try:
        Base.metadata.create_all(bind=engine)
        logger.info("Database initialized successfully.")
    except SQLAlchemyError as exc:
        logger.error("Database initialization failed: %s", exc)


def save_upload_history(
    filename: str,
    validation_status: str,
    total_records: int,
    valid_records: int,
    invalid_records: int,
    duplicate_records: int,
    missing_values: int,
) -> None:
    session = SessionLocal()
    try:
        record = UploadHistory(
            filename=filename,
            upload_time=datetime.utcnow(),
            validation_status=validation_status,
            total_records=total_records,
            valid_records=valid_records,
            invalid_records=invalid_records,
            duplicate_records=duplicate_records,
            missing_values=missing_values,
        )
        session.add(record)
        session.commit()
        logger.info("Upload history saved for %s", filename)
    except SQLAlchemyError as exc:
        session.rollback()
        logger.error("Failed to save upload history: %s", exc)
    finally:
        session.close()


def save_valid_data(rows: List[dict]) -> None:
    if not rows:
        return

    session = SessionLocal()
    try:
        objects = [EmployeeRecord(**row) for row in rows]
        session.bulk_save_objects(objects)
        session.commit()
        logger.info("Saved %d valid records to the database.", len(rows))
    except SQLAlchemyError as exc:
        session.rollback()
        logger.error("Failed to save valid records: %s", exc)
        raise
    finally:
        session.close()


def get_upload_history() -> List[UploadHistory]:
    session = SessionLocal()
    try:
        records = session.query(UploadHistory).order_by(UploadHistory.upload_time.desc()).all()
        return records
    except SQLAlchemyError as exc:
        logger.error("Failed to load upload history: %s", exc)
        return []
    finally:
        session.close()
