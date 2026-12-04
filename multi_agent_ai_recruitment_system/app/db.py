import os
from datetime import datetime
from sqlalchemy import (
    create_engine, Integer, String, Text, Date, DateTime, Float, Boolean, ForeignKey,
    LargeBinary, JSON, Index, UniqueConstraint, inspect, text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg2://postgres:postgres@pgvector:5432/recruitment")
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = "users"
    userid: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="user", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    resumes = relationship("Resume", back_populates="user", cascade="all, delete-orphan")

class Resume(Base):
    __tablename__ = "resumes"
    __table_args__ = (Index("uq_resumes_userid", "userid", unique=True),)

    resume_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    userid: Mapped[str] = mapped_column(String(36), ForeignKey("users.userid", ondelete="CASCADE"), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    extracted_name: Mapped[str | None] = mapped_column(String(255))
    experience_years: Mapped[float | None] = mapped_column(Float)
    skills: Mapped[list] = mapped_column(JSON, default=list)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    user = relationship("User", back_populates="resumes")

class Job(Base):
    __tablename__ = "jobs"
    job_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    expiry_date: Mapped[object] = mapped_column(Date, nullable=False)
    createdby: Mapped[str] = mapped_column(String(36), ForeignKey("users.userid"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class Application(Base):
    __tablename__ = "applications"
    application_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jobs.job_id", ondelete="CASCADE"), nullable=False)
    appliedby: Mapped[str] = mapped_column(String(36), ForeignKey("users.userid", ondelete="CASCADE"), nullable=False)
    resume_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("resumes.resume_id", ondelete="SET NULL"))
    candidate_id: Mapped[str] = mapped_column(String(36), nullable=False)
    result: Mapped[dict] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="applied", nullable=False)
    applied_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class JobRating(Base):
    __tablename__ = "job_ratings"
    __table_args__ = (UniqueConstraint("job_id", "userid", name="uq_job_user_rating"),)

    rating_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jobs.job_id", ondelete="CASCADE"), nullable=False)
    userid: Mapped[str] = mapped_column(String(36), ForeignKey("users.userid", ondelete="CASCADE"), nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class UserDetails(Base):
    __tablename__ = "user_details"
    userid: Mapped[str] = mapped_column(String(36), ForeignKey("users.userid", ondelete="CASCADE"), primary_key=True)
    name: Mapped[str | None] = mapped_column(String(100))
    middlename: Mapped[str | None] = mapped_column(String(100))
    surname: Mapped[str | None] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(50))
    job_experience_details: Mapped[dict] = mapped_column(JSON, default=dict)
    education_details: Mapped[list] = mapped_column(JSON, default=list)
    skills: Mapped[list] = mapped_column(JSON, default=list)
    summary: Mapped[str | None] = mapped_column(Text)
    data_use_consent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    data_use_consent_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

# Import-time initialization and table creation are intentionally in this module;
# FastAPI startup invokes initialize_database().
def initialize_database():
    if inspect(engine).has_table("resumes"):
        with engine.begin() as connection:
            connection.execute(text(
                "DELETE FROM resumes WHERE resume_id NOT IN "
                "(SELECT MAX(resume_id) FROM resumes GROUP BY userid)"
            ))
    Base.metadata.create_all(bind=engine)
    user_details_columns = {
        column["name"] for column in inspect(engine).get_columns("user_details")
    }
    with engine.begin() as connection:
        if "data_use_consent" not in user_details_columns:
            connection.execute(text(
                "ALTER TABLE user_details ADD COLUMN data_use_consent BOOLEAN NOT NULL DEFAULT FALSE"
            ))
        if "data_use_consent_at" not in user_details_columns:
            connection.execute(text(
                "ALTER TABLE user_details ADD COLUMN data_use_consent_at TIMESTAMP"
            ))
    Index("uq_resumes_userid", Resume.userid, unique=True).create(bind=engine, checkfirst=True)