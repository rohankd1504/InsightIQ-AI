export interface User {
  id: string;
  email: string;
  full_name: string;
  created_at: string;
}

export interface ColumnMeta {
  name: string;
  dtype: string;
  inferred_type: string;
  missing_count: number;
  missing_pct: number;
  unique_count: number;
}

export interface Dataset {
  id: string;
  name: string;
  original_filename: string;
  file_format: string;
  row_count: number;
  column_count: number;
  file_size_bytes: number;
  is_sample: boolean;
  is_cleaned: boolean;
  parent_dataset_id?: string | null;
  columns_meta: ColumnMeta[];
  created_at: string;
}

export interface DatasetPreview {
  dataset_id: string;
  name: string;
  total_rows: number;
  columns: string[];
  rows: Record<string, unknown>[];
}

export interface EDAResponse {
  overview: {
    row_count: number;
    column_count: number;
    numeric_count: number;
    categorical_count: number;
    duplicate_rows: number;
    total_missing: number;
    missing_pct: number;
    memory_mb: number;
    quality_score: number;
  };
  columns: Array<{
    name: string;
    dtype: string;
    inferred_type: string;
    missing_count: number;
    missing_pct: number;
    unique_count: number;
    mean?: number | null;
    median?: number | null;
    std?: number | null;
    min?: number | null;
    max?: number | null;
    q25?: number | null;
    q75?: number | null;
    skewness?: number | null;
    outlier_count?: number;
    histogram?: Array<{ bin: string; count: number; start: number; end: number }>;
    top_values?: Array<{ label: string; count: number; pct: number }>;
  }>;
  correlation: {
    columns: string[];
    matrix: number[][];
    top_pairs: Array<{ col_a: string; col_b: string; correlation: number; strength: string }>;
  };
  insights: string[];
}

export interface MLRun {
  id: string;
  dataset_id: string;
  task_type: "classification" | "regression" | "clustering";
  target_column?: string | null;
  feature_columns: string[];
  best_model_name: string;
  metrics_comparison: Array<Record<string, number | string | null>>;
  best_metrics: Record<string, number | string | null>;
  confusion_matrix?: { labels: string[]; matrix: number[][] } | null;
  roc_curve?: Array<{ fpr: number; tpr: number }> | null;
  residuals?: Array<{ actual: number; predicted: number; residual: number }> | null;
  cluster_summary?: {
    points: Array<{ x: number; y: number; cluster: number }>;
    clusters: Array<{ cluster: number; count: number; pct: number; feature_means: Record<string, number> }>;
    explained_variance: number[];
  } | null;
  feature_importance: Array<{ feature: string; importance: number; raw: number }>;
  meta?: {
    random_state?: number;
    test_size?: number;
    train_rows?: number;
    test_rows?: number;
    excluded_columns?: Array<{ column: string; reason: string }>;
    date_columns_engineered?: string[];
    raw_baselines?: Record<string, string | number>;
    formula_baseline?: {
      formula: string;
      qty_col: string;
      price_col: string;
      dataset_exact_matches: number;
      dataset_total_valid: number;
      dataset_match_pct: number;
      dataset_correlation: number;
      dataset_mae: number;
      dataset_max_diff: number;
      test_metrics: Record<string, string | number>;
    } | null;
    residuals_by_model?: Record<string, Array<{ actual: number; predicted: number; residual: number }>>;
  };
  created_at: string;
}

export interface ShapGlobalResponse {
  method: string;
  task_type: string;
  target_column: string;
  best_model_name?: string;
  classes?: string[] | null;
  expected_value: number;
  global_summary: Array<{
    feature: string;
    mean_abs_shap: number;
    share_pct: number;
    direction: string;
    impact_corr: number;
  }>;
  narrative: string;
  feature_columns: string[];
  date_columns?: string[];
  excluded_columns?: Array<{ column: string; reason: string }>;
  raw_baselines?: Record<string, string | number>;
  formula_baseline?: {
    formula: string;
    dataset_match_pct: number;
    dataset_correlation: number;
    dataset_mae: number;
  } | null;
}

export interface PredictExplainResponse {
  prediction: string | number;
  probabilities?: Record<string, number> | null;
  confidence_level?: "High" | "Moderate" | "Low" | null;
  confidence_pct?: number | null;
  explanation_text?: string;
  base_value: number;
  method: string;
  best_model_name?: string;
  contributions: Array<{
    feature: string;
    shap_value: number;
    abs_value: number;
    direction: string;
  }>;
  input_used: Record<string, unknown>;
  model_predictions?: Array<{
    model: string;
    prediction: string | number;
    is_best: boolean;
    metrics: Record<string, string | number | null>;
  }>;
  baseline_prediction?: {
    model: string;
    formula: string;
    prediction: number;
    metrics: Record<string, string | number | null>;
  } | null;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  provider_used: string;
  created_at: string;
}

export interface AISettings {
  provider: "builtin" | "auto" | "cloudflare" | "openai" | "gemini" | "anthropic";
  apiKey: string;
  cloudflareAccountId?: string;
  model: string;
}
