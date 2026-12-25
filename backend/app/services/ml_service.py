from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import PCA
from sklearn.ensemble import (
    GradientBoostingClassifier,
    GradientBoostingRegressor,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, LogisticRegression, Ridge
from sklearn.metrics import (
    accuracy_score,
    calinski_harabasz_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    roc_curve,
    silhouette_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

from app.config import settings
from app.services.feature_engineering import (
    detect_date_columns,
    detect_id_columns,
    engineer_features,
)


def _build_preprocessor(X: pd.DataFrame) -> Tuple[ColumnTransformer, List[str], List[str]]:
    numeric_cols = X.select_dtypes(include=[np.number]).columns.tolist()
    cat_cols = [c for c in X.columns if c not in numeric_cols]

    transformers = []
    if numeric_cols:
        transformers.append(
            (
                "num",
                Pipeline([
                    ("imputer", SimpleImputer(strategy="median")),
                    ("scaler", StandardScaler()),
                ]),
                numeric_cols,
            )
        )
    if cat_cols:
        transformers.append(
            (
                "cat",
                Pipeline([
                    ("imputer", SimpleImputer(strategy="most_frequent")),
                    ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
                ]),
                cat_cols,
            )
        )
    return ColumnTransformer(transformers=transformers, remainder="drop"), numeric_cols, cat_cols


def _get_feature_names(preprocessor: ColumnTransformer, numeric_cols: List[str], cat_cols: List[str]) -> List[str]:
    names: List[str] = list(numeric_cols)
    if cat_cols:
        try:
            ohe = preprocessor.named_transformers_["cat"].named_steps["onehot"]
            names.extend(ohe.get_feature_names_out(cat_cols).tolist())
        except Exception:
            names.extend(cat_cols)
    return names


def _extract_importance(pipeline: Pipeline, feature_names: List[str]) -> List[Dict[str, Any]]:
    model = pipeline.named_steps["model"]
    raw_imp = None
    if hasattr(model, "feature_importances_"):
        raw_imp = model.feature_importances_
    elif hasattr(model, "coef_"):
        coef = np.asarray(model.coef_)
        raw_imp = np.mean(np.abs(coef), axis=0) if coef.ndim > 1 else np.abs(coef)

    if raw_imp is None or len(raw_imp) != len(feature_names):
        return []

    total = float(np.sum(np.abs(raw_imp))) or 1.0
    items = [
        {"feature": str(name), "importance": round(float(abs(val) / total), 4), "raw": round(float(val), 4)}
        for name, val in zip(feature_names, raw_imp)
    ]
    items.sort(key=lambda x: x["importance"], reverse=True)
    return items[:20]


def _check_sales_formula_baseline(
    work_df: pd.DataFrame,
    target_column: str,
    y_test_idx: pd.Index,
) -> Optional[Dict[str, Any]]:
    """If quantity and unit_price_inr exist, evaluate quantity * unit_price_inr as an honest baseline."""
    cols_lower = {c.lower(): c for c in work_df.columns}
    qty_col = cols_lower.get("quantity")
    price_col = cols_lower.get("unit_price_inr") or cols_lower.get("unit_price")
    if not qty_col or not price_col or target_column in (qty_col, price_col):
        return None

    qty_all = pd.to_numeric(work_df[qty_col], errors="coerce")
    price_all = pd.to_numeric(work_df[price_col], errors="coerce")
    target_all = pd.to_numeric(work_df[target_column], errors="coerce")
    prod_all = qty_all * price_all

    valid_all = prod_all.notna() & target_all.notna()
    if int(valid_all.sum()) < 10:
        return None

    diff_all = (target_all[valid_all] - prod_all[valid_all]).abs()
    corr = float(target_all[valid_all].corr(prod_all[valid_all]))
    exact_matches = int((diff_all < 0.01).sum())
    total_valid = int(valid_all.sum())

    # Only report as deterministic baseline if strongly correlated
    if abs(corr) < 0.7:
        return None

    # Evaluate on the exact same test split
    test_mask = prod_all.loc[y_test_idx].notna() & target_all.loc[y_test_idx].notna()
    y_true_t = target_all.loc[y_test_idx][test_mask].values
    y_pred_t = prod_all.loc[y_test_idx][test_mask].values

    if len(y_true_t) == 0:
        return None

    return {
        "formula": f"{qty_col} × {price_col}",
        "qty_col": qty_col,
        "price_col": price_col,
        "dataset_exact_matches": exact_matches,
        "dataset_total_valid": total_valid,
        "dataset_match_pct": round(exact_matches / total_valid * 100, 2),
        "dataset_correlation": round(corr, 6),
        "dataset_mae": round(float(diff_all.mean()), 2),
        "dataset_max_diff": round(float(diff_all.max()), 2),
        "test_metrics": {
            "model": f"Formula ({qty_col} × {price_col})",
            "r2_score": round(float(r2_score(y_true_t, y_pred_t)), 4),
            "mae": round(float(mean_absolute_error(y_true_t, y_pred_t)), 2),
            "rmse": round(float(np.sqrt(mean_squared_error(y_true_t, y_pred_t))), 2),
        },
    }


def _compute_residuals_payload(y_true: np.ndarray, y_pred: np.ndarray, limit: int = 120) -> List[Dict[str, float]]:
    return [
        {
            "actual": round(float(a), 2),
            "predicted": round(float(p), 2),
            "residual": round(float(a - p), 2),
        }
        for a, p in list(zip(y_true, y_pred))[:limit]
    ]


def train_and_compare(
    df: pd.DataFrame,
    run_id: str,
    task_type: str,
    target_column: Optional[str] = None,
    feature_columns: Optional[List[str]] = None,
    test_size: float = 0.2,
    n_clusters: int = 3,
    random_state: int = 42,
) -> Dict[str, Any]:
    if task_type == "clustering":
        return _run_clustering(df, run_id, feature_columns, n_clusters, random_state)

    if not target_column or target_column not in df.columns:
        raise ValueError("Please select a valid target column for supervised learning.")

    work = df.dropna(subset=[target_column]).copy()
    if len(work) < 20:
        raise ValueError("At least 20 non-null rows are required to train ML models.")

    candidate_cols = (
        [c for c in feature_columns if c in work.columns and c != target_column]
        if feature_columns
        else [c for c in work.columns if c != target_column]
    )

    if not candidate_cols:
        raise ValueError("Please select at least one feature column.")

    # Detect date columns -> extract calendar features; detect ID columns -> exclude completely
    date_cols = detect_date_columns(work, candidate_cols)
    excluded_id_info = detect_id_columns(work, candidate_cols, date_cols)
    excluded_names = {e["column"] for e in excluded_id_info}
    selected = [c for c in candidate_cols if c not in excluded_names]

    if not selected:
        raise ValueError("All selected feature columns were unique identifiers. Please include predictive features.")

    # Build engineered feature dataframe (same function used during What-If inference)
    X_eng = engineer_features(work, selected, date_cols)
    y_raw = work[target_column].copy()

    preprocessor, numeric_cols, cat_cols = _build_preprocessor(X_eng)

    model_path = str(settings.storage_path / "models" / f"{run_id}.joblib")
    Path(model_path).parent.mkdir(parents=True, exist_ok=True)

    # ---------- Classification ----------
    if task_type == "classification":
        if pd.api.types.is_numeric_dtype(y_raw) and y_raw.nunique(dropna=True) > 25:
            raise ValueError(
                f"Target column '{target_column}' has {y_raw.nunique(dropna=True)} unique numeric values — it looks continuous. "
                "Please choose 'Regression' instead of 'Classification'."
            )
        le = LabelEncoder()
        y = le.fit_transform(y_raw.astype(str))
        classes = [str(c) for c in le.classes_]
        if len(classes) < 2:
            raise ValueError("Target column must have at least 2 distinct classes for classification.")

        stratify = y if np.min(np.bincount(y)) >= 2 else None
        X_train, X_test, y_train, y_test = train_test_split(
            X_eng, y, test_size=test_size, random_state=random_state, stratify=stratify
        )

        candidates = {
            "Logistic Regression": LogisticRegression(max_iter=1000, random_state=random_state),
            "Decision Tree": DecisionTreeClassifier(max_depth=8, random_state=random_state),
            "Random Forest": RandomForestClassifier(n_estimators=120, max_depth=12, random_state=random_state),
            "Gradient Boosting": GradientBoostingClassifier(n_estimators=100, random_state=random_state),
        }

        comparison = []
        all_pipelines: Dict[str, Pipeline] = {}
        best_score = -1.0
        best_name = ""
        best_pipe = None
        best_preds = None
        best_proba = None

        for name, estimator in candidates.items():
            pipe = Pipeline([("preprocessor", clone(preprocessor)), ("model", estimator)])
            pipe.fit(X_train, y_train)
            all_pipelines[name] = pipe
            preds = pipe.predict(X_test)
            acc = accuracy_score(y_test, preds)
            f1 = f1_score(y_test, preds, average="weighted", zero_division=0)
            prec = precision_score(y_test, preds, average="weighted", zero_division=0)
            rec = recall_score(y_test, preds, average="weighted", zero_division=0)
            auc = None
            proba = None
            if hasattr(pipe, "predict_proba"):
                proba = pipe.predict_proba(X_test)
                try:
                    if len(classes) == 2:
                        auc = roc_auc_score(y_test, proba[:, 1])
                    else:
                        auc = roc_auc_score(y_test, proba, multi_class="ovr", average="weighted")
                except Exception:
                    auc = None

            row = {
                "model": name,
                "accuracy": round(float(acc), 4),
                "f1_score": round(float(f1), 4),
                "precision": round(float(prec), 4),
                "recall": round(float(rec), 4),
                "roc_auc": round(float(auc), 4) if auc is not None else None,
            }
            comparison.append(row)
            if f1 > best_score:
                best_score = f1
                best_name = name
                best_pipe = pipe
                best_preds = preds
                best_proba = proba

        comparison.sort(key=lambda r: r["f1_score"], reverse=True)
        best_metrics = comparison[0]

        cm = confusion_matrix(y_test, best_preds).tolist()
        cm_payload = {"labels": classes, "matrix": cm}

        roc_payload = None
        if len(classes) == 2 and best_proba is not None:
            fpr, tpr, _ = roc_curve(y_test, best_proba[:, 1])
            step = max(1, len(fpr) // 30)
            roc_payload = [
                {"fpr": round(float(f), 4), "tpr": round(float(t), 4)}
                for f, t in zip(fpr[::step], tpr[::step])
            ]

        feature_names = _get_feature_names(best_pipe.named_steps["preprocessor"], numeric_cols, cat_cols)
        feat_imp = _extract_importance(best_pipe, feature_names)

        # Build baseline raw input values (median/mode) for What-If form
        raw_baselines = {}
        for col in selected:
            if col in date_cols:
                mode_v = work[col].dropna().mode()
                raw_baselines[col] = str(mode_v.iloc[0]) if not mode_v.empty else ""
            elif pd.api.types.is_numeric_dtype(work[col]):
                raw_baselines[col] = round(float(work[col].median()), 2)
            else:
                mode_v = work[col].dropna().mode()
                raw_baselines[col] = str(mode_v.iloc[0]) if not mode_v.empty else ""

        joblib.dump(
            {
                "pipeline": best_pipe,
                "all_pipelines": all_pipelines,
                "metrics_by_model": {r["model"]: r for r in comparison},
                "best_model_name": best_name,
                "task_type": task_type,
                "target_column": target_column,
                "feature_columns": selected,
                "date_columns": date_cols,
                "excluded_columns": excluded_id_info,
                "numeric_cols": numeric_cols,
                "cat_cols": cat_cols,
                "feature_names": feature_names,
                "classes": classes,
                "raw_baselines": raw_baselines,
                "formula_baseline": None,
                "X_background": X_train.head(80),
            },
            model_path,
        )

        return {
            "task_type": task_type,
            "target_column": target_column,
            "feature_columns": selected,
            "best_model_name": best_name,
            "model_path": model_path,
            "metrics_comparison": comparison,
            "best_metrics": best_metrics,
            "confusion_matrix": cm_payload,
            "roc_curve": roc_payload,
            "residuals": None,
            "cluster_summary": None,
            "feature_importance": feat_imp,
            "meta": {
                "random_state": random_state,
                "test_size": test_size,
                "train_rows": int(len(X_train)),
                "test_rows": int(len(X_test)),
                "excluded_columns": excluded_id_info,
                "date_columns_engineered": date_cols,
                "raw_baselines": raw_baselines,
                "formula_baseline": None,
                "residuals_by_model": {},
            },
        }

    # ---------- Regression ----------
    y = pd.to_numeric(y_raw, errors="coerce")
    valid_mask = y.notna()
    work_valid = work.loc[valid_mask]
    X_eng = X_eng.loc[valid_mask]
    y_series = y.loc[valid_mask]

    if len(y_series) < 20:
        raise ValueError("Target column must contain at least 20 numeric values for regression.")

    # Single shared train/test split & random_state for ALL regression models and baseline
    X_train, X_test, y_train, y_test = train_test_split(
        X_eng, y_series, test_size=test_size, random_state=random_state
    )

    candidates = {
        "Linear Regression": LinearRegression(),
        "Ridge Regression": Ridge(alpha=1.0),
        "Decision Tree": DecisionTreeRegressor(max_depth=8, random_state=random_state),
        "Random Forest": RandomForestRegressor(n_estimators=200, max_depth=14, random_state=random_state),
        "Gradient Boosting": GradientBoostingRegressor(n_estimators=200, learning_rate=0.08, max_depth=4, random_state=random_state),
    }

    comparison = []
    all_pipelines: Dict[str, Pipeline] = {}
    residuals_by_model: Dict[str, List[Dict[str, float]]] = {}
    best_r2 = -1e9
    best_name = ""
    best_pipe = None
    best_preds = None

    for name, estimator in candidates.items():
        # Fresh clone of the identical preprocessing pipeline per model
        pipe = Pipeline([("preprocessor", clone(preprocessor)), ("model", estimator)])
        pipe.fit(X_train, y_train.values)
        all_pipelines[name] = pipe
        preds = pipe.predict(X_test)
        r2 = r2_score(y_test.values, preds)
        mae = mean_absolute_error(y_test.values, preds)
        rmse = float(np.sqrt(mean_squared_error(y_test.values, preds)))

        row = {
            "model": name,
            "r2_score": round(float(r2), 4),
            "mae": round(float(mae), 2),
            "rmse": round(float(rmse), 2),
        }
        comparison.append(row)
        residuals_by_model[name] = _compute_residuals_payload(y_test.values, preds)

        if r2 > best_r2:
            best_r2 = r2
            best_name = name
            best_pipe = pipe
            best_preds = preds

    # Optional deterministic formula baseline (e.g. quantity * unit_price_inr)
    formula_baseline = _check_sales_formula_baseline(work_valid, target_column, y_test.index)
    if formula_baseline:
        comparison.append(formula_baseline["test_metrics"])

    comparison.sort(key=lambda r: r["r2_score"], reverse=True)
    # Best trained ML model (exclude formula baseline from being saved as the fitted sklearn pipeline)
    best_ml_metrics = next(r for r in comparison if r["model"] in all_pipelines)

    residuals_sample = residuals_by_model.get(best_name, _compute_residuals_payload(y_test.values, best_preds))

    feature_names = _get_feature_names(best_pipe.named_steps["preprocessor"], numeric_cols, cat_cols)
    feat_imp = _extract_importance(best_pipe, feature_names)

    raw_baselines = {}
    for col in selected:
        if col in date_cols:
            mode_v = work_valid[col].dropna().mode()
            raw_baselines[col] = str(mode_v.iloc[0]) if not mode_v.empty else ""
        elif pd.api.types.is_numeric_dtype(work_valid[col]):
            raw_baselines[col] = round(float(work_valid[col].median()), 2)
        else:
            mode_v = work_valid[col].dropna().mode()
            raw_baselines[col] = str(mode_v.iloc[0]) if not mode_v.empty else ""

    joblib.dump(
        {
            "pipeline": best_pipe,
            "all_pipelines": all_pipelines,
            "metrics_by_model": {r["model"]: r for r in comparison},
            "best_model_name": best_name,
            "task_type": task_type,
            "target_column": target_column,
            "feature_columns": selected,
            "date_columns": date_cols,
            "excluded_columns": excluded_id_info,
            "numeric_cols": numeric_cols,
            "cat_cols": cat_cols,
            "feature_names": feature_names,
            "classes": None,
            "raw_baselines": raw_baselines,
            "formula_baseline": formula_baseline,
            "X_background": X_train.head(80),
        },
        model_path,
    )

    return {
        "task_type": task_type,
        "target_column": target_column,
        "feature_columns": selected,
        "best_model_name": best_name,
        "model_path": model_path,
        "metrics_comparison": comparison,
        "best_metrics": best_ml_metrics,
        "confusion_matrix": None,
        "roc_curve": None,
        "residuals": residuals_sample,
        "cluster_summary": None,
        "feature_importance": feat_imp,
        "meta": {
            "random_state": random_state,
            "test_size": test_size,
            "train_rows": int(len(X_train)),
            "test_rows": int(len(X_test)),
            "excluded_columns": excluded_id_info,
            "date_columns_engineered": date_cols,
            "raw_baselines": raw_baselines,
            "formula_baseline": formula_baseline,
            "residuals_by_model": residuals_by_model,
        },
    }


def _run_clustering(
    df: pd.DataFrame,
    run_id: str,
    feature_columns: Optional[List[str]],
    n_clusters: int,
    random_state: int,
) -> Dict[str, Any]:
    if feature_columns:
        selected = [c for c in feature_columns if c in df.columns and pd.api.types.is_numeric_dtype(df[c])]
    else:
        selected = df.select_dtypes(include=[np.number]).columns.tolist()

    if len(selected) < 2:
        raise ValueError("Clustering requires at least 2 numeric feature columns.")

    X = df[selected].copy()
    imputer = SimpleImputer(strategy="median")
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(imputer.fit_transform(X))

    candidates = {
        "K-Means": KMeans(n_clusters=n_clusters, random_state=random_state, n_init=10),
        "Agglomerative": AgglomerativeClustering(n_clusters=n_clusters),
    }

    comparison = []
    best_sil = -2.0
    best_name = ""
    best_labels = None

    for name, algo in candidates.items():
        labels = algo.fit_predict(X_scaled)
        sil = silhouette_score(X_scaled, labels) if len(set(labels)) > 1 else 0.0
        ch = calinski_harabasz_score(X_scaled, labels) if len(set(labels)) > 1 else 0.0
        comparison.append({
            "model": name,
            "silhouette_score": round(float(sil), 4),
            "calinski_harabasz": round(float(ch), 2),
            "n_clusters": n_clusters,
        })
        if sil > best_sil:
            best_sil = sil
            best_name = name
            best_labels = labels

    comparison.sort(key=lambda r: r["silhouette_score"], reverse=True)

    pca = PCA(n_components=2, random_state=random_state)
    coords = pca.fit_transform(X_scaled)
    points = [
        {
            "x": round(float(coords[i, 0]), 3),
            "y": round(float(coords[i, 1]), 3),
            "cluster": int(best_labels[i]),
        }
        for i in range(min(len(coords), 350))
    ]

    profile_df = df[selected].copy()
    profile_df["_cluster"] = best_labels
    clusters = []
    for cid in sorted(profile_df["_cluster"].unique()):
        sub = profile_df[profile_df["_cluster"] == cid]
        means = {col: round(float(sub[col].mean()), 2) for col in selected}
        clusters.append({
            "cluster": int(cid),
            "count": int(len(sub)),
            "pct": round(len(sub) / len(profile_df) * 100, 1),
            "feature_means": means,
        })

    return {
        "task_type": "clustering",
        "target_column": None,
        "feature_columns": selected,
        "best_model_name": f"{best_name} (k={n_clusters})",
        "model_path": None,
        "metrics_comparison": comparison,
        "best_metrics": comparison[0],
        "confusion_matrix": None,
        "roc_curve": None,
        "residuals": None,
        "cluster_summary": {
            "points": points,
            "clusters": clusters,
            "explained_variance": [round(float(v * 100), 1) for v in pca.explained_variance_ratio_],
        },
        "feature_importance": [],
        "meta": {"random_state": random_state, "excluded_columns": [], "date_columns_engineered": []},
    }
