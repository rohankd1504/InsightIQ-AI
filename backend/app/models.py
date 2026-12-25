import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, DateTime, ForeignKey, Text, JSON, Boolean
from sqlalchemy.orm import relationship
from app.database import Base


def generate_id() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=generate_id)
    email = Column(String(255), unique=True, index=True, nullable=False)
    full_name = Column(String(255), nullable=False, default="")
    password_hash = Column(String(512), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)

    datasets = relationship("Dataset", back_populates="owner", cascade="all, delete-orphan")
    reset_tokens = relationship("PasswordResetToken", back_populates="user", cascade="all, delete-orphan")


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(String(36), primary_key=True, default=generate_id)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(128), unique=True, index=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)

    user = relationship("User", back_populates="reset_tokens")


class Dataset(Base):
    __tablename__ = "datasets"

    id = Column(String(36), primary_key=True, default=generate_id)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    name = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    file_path = Column(Text, nullable=False)
    file_format = Column(String(20), nullable=False, default="csv")
    row_count = Column(Integer, default=0)
    column_count = Column(Integer, default=0)
    file_size_bytes = Column(Integer, default=0)
    is_sample = Column(Boolean, default=False)
    is_cleaned = Column(Boolean, default=False)
    parent_dataset_id = Column(String(36), nullable=True)
    columns_meta = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=utc_now)

    owner = relationship("User", back_populates="datasets")
    preprocessing_runs = relationship("PreprocessingRun", back_populates="dataset", cascade="all, delete-orphan")
    ml_runs = relationship("MLModelRun", back_populates="dataset", cascade="all, delete-orphan")
    chat_messages = relationship("ChatMessage", back_populates="dataset", cascade="all, delete-orphan")


class PreprocessingRun(Base):
    __tablename__ = "preprocessing_runs"

    id = Column(String(36), primary_key=True, default=generate_id)
    dataset_id = Column(String(36), ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    output_dataset_id = Column(String(36), nullable=True)
    config = Column(JSON, default=dict)
    summary = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=utc_now)

    dataset = relationship("Dataset", back_populates="preprocessing_runs")


class MLModelRun(Base):
    __tablename__ = "ml_runs"

    id = Column(String(36), primary_key=True, default=generate_id)
    dataset_id = Column(String(36), ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    task_type = Column(String(32), nullable=False)  # classification | regression | clustering
    target_column = Column(String(255), nullable=True)
    feature_columns = Column(JSON, default=list)
    best_model_name = Column(String(128), nullable=False)
    model_path = Column(Text, nullable=True)
    metrics_comparison = Column(JSON, default=list)
    best_metrics = Column(JSON, default=dict)
    confusion_matrix = Column(JSON, nullable=True)
    roc_curve = Column(JSON, nullable=True)
    residuals = Column(JSON, nullable=True)
    cluster_summary = Column(JSON, nullable=True)
    feature_importance = Column(JSON, default=list)
    meta = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=utc_now)

    dataset = relationship("Dataset", back_populates="ml_runs")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(String(36), primary_key=True, default=generate_id)
    dataset_id = Column(String(36), ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), nullable=False)  # user | assistant
    content = Column(Text, nullable=False)
    provider_used = Column(String(64), default="built-in")
    created_at = Column(DateTime(timezone=True), default=utc_now)

    dataset = relationship("Dataset", back_populates="chat_messages")
