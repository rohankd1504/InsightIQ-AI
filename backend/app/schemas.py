from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


# ---------- Auth ----------
class UserRegister(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=12, max_length=128)
    full_name: str = Field(default="", max_length=255)


class UserLogin(BaseModel):
    email: str
    password: str


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=20, max_length=512)
    new_password: str = Field(..., min_length=12, max_length=128)


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------- Datasets ----------
class DatasetOut(BaseModel):
    id: str
    name: str
    original_filename: str
    file_format: str
    row_count: int
    column_count: int
    file_size_bytes: int
    is_sample: bool
    is_cleaned: bool
    parent_dataset_id: Optional[str] = None
    columns_meta: List[Dict[str, Any]] = []
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------- Preprocessing ----------
class PreprocessRequest(BaseModel):
    drop_duplicates: bool = True
    missing_numeric_strategy: str = Field(default="median", pattern="^(median|mean|zero|drop_rows)$")
    missing_categorical_strategy: str = Field(default="mode", pattern="^(mode|unknown|drop_rows)$")
    drop_high_missing_threshold: float = Field(default=0.7, ge=0.1, le=1.0)
    handle_outliers: str = Field(default="clip_iqr", pattern="^(none|clip_iqr|remove_iqr)$")
    encode_categoricals: str = Field(default="none", pattern="^(none|label|onehot)$")
    scale_numerics: str = Field(default="none", pattern="^(none|standard|minmax)$")
    save_as_new: bool = True
    new_name: Optional[str] = None


# ---------- ML Studio ----------
class MLTrainRequest(BaseModel):
    task_type: str = Field(..., pattern="^(classification|regression|clustering)$")
    target_column: Optional[str] = None
    feature_columns: Optional[List[str]] = None
    test_size: float = Field(default=0.2, ge=0.1, le=0.4)
    n_clusters: int = Field(default=3, ge=2, le=10)
    random_state: int = 42


class PredictRequest(BaseModel):
    input_data: Dict[str, Any]


# ---------- AI Analyst ----------
class AnalystQueryRequest(BaseModel):
    dataset_id: str
    question: str = Field(..., min_length=1, max_length=4000)
    provider: str = Field(default="builtin", pattern="^(builtin|auto|cloudflare|openai|gemini|anthropic)$")
    api_key: Optional[str] = None
    cloudflare_account_id: Optional[str] = None
    model: Optional[str] = None
