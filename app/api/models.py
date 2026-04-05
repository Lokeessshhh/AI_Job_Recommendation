"""
SQLAlchemy Models for PostgreSQL
"""

from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.api.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="uuid_generate_v4()")
    name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    phone = Column(String(50))
    parsed_resume = Column(JSONB, nullable=False)
    search_queries = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default="CURRENT_TIMESTAMP")
    updated_at = Column(DateTime(timezone=True), server_default="CURRENT_TIMESTAMP", onupdate="CURRENT_TIMESTAMP")


class ScrapedJob(Base):
    __tablename__ = "scraped_jobs"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="uuid_generate_v4()")
    job_id = Column(String(100), nullable=False, index=True)
    source = Column(String(50), nullable=False, index=True)

    # Core fields
    job_title = Column(Text, nullable=False)
    company = Column(Text)
    location = Column(Text)
    salary = Column(Text)
    job_url = Column(Text)
    description = Column(Text)
    has_easy_apply = Column(Boolean, default=False)

    # Structured metadata
    posted_time = Column(Text)
    workplace_type = Column(Text)
    job_type = Column(Text)
    company_logo = Column(Text)
    applicants = Column(Text)
    is_promoted = Column(Boolean, default=False)

    # Hiring team (JSONB array)
    hiring_team = Column(JSONB)

    scraped_at = Column(DateTime(timezone=True), server_default="CURRENT_TIMESTAMP")

    recommendations = relationship("Recommendation", back_populates="job")


class Recommendation(Base):
    __tablename__ = "recommendations"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="uuid_generate_v4()")
    job_id = Column(UUID(as_uuid=True), ForeignKey("scraped_jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True)
    recommendation_score = Column(Float, nullable=False, index=True)
    content_similarity = Column(Float)
    knowledge_score = Column(Float)
    implicit_score = Column(Float)
    recommended_at = Column(DateTime(timezone=True), server_default="CURRENT_TIMESTAMP")

    job = relationship("ScrapedJob", back_populates="recommendations")


class TaskLog(Base):
    __tablename__ = "task_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="uuid_generate_v4()")
    task_id = Column(String(20), unique=True, nullable=False, index=True)
    task_type = Column(String(100), nullable=False)
    status = Column(String(20), nullable=False, default="running")
    progress = Column(Integer, nullable=False, default=0)
    message = Column(Text)
    output = Column(Text)
    error = Column(Text)
    started_at = Column(DateTime(timezone=True), server_default="CURRENT_TIMESTAMP")
    completed_at = Column(DateTime(timezone=True))
