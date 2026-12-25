from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd

from app.services.ml_service import engineer_features
from app.services.model_security import safe_load_model


def _normalize_shap_values(shap_vals: Any, n_features: int) -> np.ndarray:
    """Normalize SHAP output across binary, multiclass, and regression shapes to 2D (n_samples, n_features)."""
    if isinstance(shap_vals, list):
        # Multi-class list: take positive class for binary or mean abs across classes
        arr = shap_vals[1] if len(shap_vals) == 2 else np.mean(np.abs(np.stack(shap_vals, axis=0)), axis=0)
        return np.asarray(arr)
    arr = np.asarray(shap_vals)
    if arr.ndim == 3:
        # (n_samples, n_features, n_classes)
        if arr.shape[2] == 2:
            return arr[:, :, 1]
        return np.mean(np.abs(arr), axis=2)
    if arr.ndim == 1:
        return arr.reshape(1, -1)
    return arr[:, :n_features]


def compute_global_shap(model_path: str) -> Dict[str, Any]:
    bundle = safe_load_model(model_path)
    pipe = bundle["pipeline"]
    preprocessor = pipe.named_steps["preprocessor"]
    model = pipe.named_steps["model"]
    feature_names: List[str] = bundle["feature_names"]
    X_bg: pd.DataFrame = bundle["X_background"]

    X_trans = preprocessor.transform(X_bg)
    if hasattr(X_trans, "toarray"):
        X_trans = X_trans.toarray()
    X_trans = np.asarray(X_trans, dtype=float)

    method_used = "shap"
    shap_matrix: Optional[np.ndarray] = None
    expected_value: float = 0.0

    try:
        import shap

        if hasattr(model, "estimators_") or model.__class__.__name__.startswith("DecisionTree"):
            explainer = shap.TreeExplainer(model)
            sv = explainer.shap_values(X_trans[:50])
            ev = explainer.expected_value
            if isinstance(ev, (list, np.ndarray)):
                ev_arr = np.asarray(ev).flatten()
                expected_value = float(ev_arr[1] if len(ev_arr) == 2 else ev_arr[0])
            else:
                expected_value = float(ev)
        elif hasattr(model, "coef_"):
            explainer = shap.LinearExplainer(model, X_trans[:50])
            sv = explainer.shap_values(X_trans[:50])
            ev = explainer.expected_value
            if isinstance(ev, (list, np.ndarray)):
                ev_arr = np.asarray(ev).flatten()
                expected_value = float(ev_arr[1] if len(ev_arr) == 2 else ev_arr[0])
            else:
                expected_value = float(ev)
        else:
            explainer = shap.KernelExplainer(model.predict, X_trans[:20])
            sv = explainer.shap_values(X_trans[:20])
            expected_value = float(np.mean(explainer.expected_value))

        shap_matrix = _normalize_shap_values(sv, X_trans.shape[1])
    except Exception:
        # Fallback: scaled feature contribution using model coefficients or feature_importances_
        method_used = "model-importance-fallback"
        if hasattr(model, "feature_importances_"):
            imp = np.asarray(model.feature_importances_)
            shap_matrix = (X_trans[:50] - np.mean(X_trans[:50], axis=0)) * imp
        elif hasattr(model, "coef_"):
            coef = np.asarray(model.coef_)
            if coef.ndim > 1:
                coef = coef[1] if coef.shape[0] == 2 else np.mean(np.abs(coef), axis=0)
            shap_matrix = (X_trans[:50] - np.mean(X_trans[:50], axis=0)) * coef
        else:
            shap_matrix = np.zeros((min(20, X_trans.shape[0]), X_trans.shape[1]))

    mean_abs = np.mean(np.abs(shap_matrix), axis=0)
    total = float(np.sum(mean_abs)) or 1.0

    # Summary beeswarm-like aggregated bars (plus directional correlation)
    summary_items = []
    for i, name in enumerate(feature_names):
        vals = shap_matrix[:, i]
        feat_vals = X_trans[: len(vals), i]
        corr = 0.0
        if np.std(vals) > 1e-8 and np.std(feat_vals) > 1e-8:
            corr = float(np.corrcoef(feat_vals, vals)[0, 1])
        summary_items.append({
            "feature": str(name),
            "mean_abs_shap": round(float(mean_abs[i]), 5),
            "share_pct": round(float(mean_abs[i] / total * 100), 2),
            "direction": "Positive" if corr >= 0.05 else "Negative" if corr <= -0.05 else "Mixed",
            "impact_corr": round(corr, 3),
        })
    summary_items.sort(key=lambda x: x["mean_abs_shap"], reverse=True)

    # Human-readable narrative
    top3 = summary_items[:3]
    narrative = (
        f"Top drivers of '{bundle['target_column']}' are "
        + ", ".join(f"{t['feature']} ({t['share_pct']}% share, {t['direction'].lower()} impact)" for t in top3)
        + "."
        if top3
        else "No dominant feature impacts found."
    )

    return {
        "method": method_used,
        "task_type": bundle["task_type"],
        "target_column": bundle["target_column"],
        "best_model_name": bundle.get("best_model_name"),
        "classes": bundle["classes"],
        "expected_value": round(expected_value, 4),
        "global_summary": summary_items[:15],
        "narrative": narrative,
        "feature_columns": bundle["feature_columns"],
        "date_columns": bundle.get("date_columns", []),
        "excluded_columns": bundle.get("excluded_columns", []),
        "raw_baselines": bundle.get("raw_baselines", {}),
        "formula_baseline": bundle.get("formula_baseline"),
    }


def predict_and_explain_row(model_path: str, input_data: Dict[str, Any]) -> Dict[str, Any]:
    bundle = safe_load_model(model_path)
    pipe = bundle["pipeline"]
    all_pipelines: Dict[str, Any] = bundle.get("all_pipelines") or {bundle.get("best_model_name", "Best Model"): pipe}
    metrics_by_model: Dict[str, Dict[str, Any]] = bundle.get("metrics_by_model") or {}
    preprocessor = pipe.named_steps["preprocessor"]
    model = pipe.named_steps["model"]
    feature_columns: List[str] = bundle["feature_columns"]
    date_cols: List[str] = bundle.get("date_columns", [])
    raw_baselines: Dict[str, Any] = bundle.get("raw_baselines", {})
    feature_names: List[str] = bundle["feature_names"]
    numeric_cols: List[str] = bundle["numeric_cols"]
    X_bg: pd.DataFrame = bundle["X_background"]
    formula_baseline = bundle.get("formula_baseline")

    # Build a single-row RAW dataframe using exact median/mode baselines for blank fields
    row_dict: Dict[str, Any] = {}
    for col in feature_columns:
        val = input_data.get(col)
        baseline = raw_baselines.get(col)
        if col in date_cols:
            row_dict[col] = str(val).strip() if val not in (None, "") else str(baseline or "")
        elif col in numeric_cols:
            try:
                row_dict[col] = float(val) if val not in (None, "") else float(baseline if baseline is not None else X_bg[col].median())
            except Exception:
                row_dict[col] = float(baseline if baseline is not None else X_bg[col].median())
        else:
            row_dict[col] = str(val) if val not in (None, "") else str(baseline or "")

    # Apply the EXACT same feature engineering used during training
    df_raw_one = pd.DataFrame([row_dict])
    df_one = engineer_features(df_raw_one, feature_columns, date_cols)
    pred = pipe.predict(df_one)[0]

    prediction_label: Any = None
    probabilities: Optional[Dict[str, float]] = None
    if bundle["task_type"] == "classification":
        classes = bundle["classes"]
        prediction_label = classes[int(pred)]
        if hasattr(pipe, "predict_proba"):
            probs = pipe.predict_proba(df_one)[0]
            probabilities = {str(c): round(float(p), 4) for c, p in zip(classes, probs)}
    else:
        prediction_label = round(float(pred), 2)

    # Compute side-by-side predictions from ALL trained models on the exact same preprocessed input
    model_predictions: List[Dict[str, Any]] = []
    for m_name, m_pipe in all_pipelines.items():
        try:
            m_pred = m_pipe.predict(df_one)[0]
            if bundle["task_type"] == "classification":
                m_val: Any = bundle["classes"][int(m_pred)]
            else:
                m_val = round(float(m_pred), 2)
            model_predictions.append({
                "model": m_name,
                "prediction": m_val,
                "is_best": m_name == bundle.get("best_model_name"),
                "metrics": metrics_by_model.get(m_name, {}),
            })
        except Exception:
            continue

    # Deterministic baseline prediction (e.g., quantity * unit_price_inr) using the exact same input values
    baseline_prediction: Optional[Dict[str, Any]] = None
    if formula_baseline and bundle["task_type"] == "regression":
        qty_col = formula_baseline.get("qty_col")
        price_col = formula_baseline.get("price_col")
        if qty_col in row_dict and price_col in row_dict:
            try:
                b_val = round(float(row_dict[qty_col]) * float(row_dict[price_col]), 2)
                baseline_prediction = {
                    "model": formula_baseline["test_metrics"]["model"],
                    "formula": formula_baseline["formula"],
                    "prediction": b_val,
                    "metrics": formula_baseline["test_metrics"],
                }
            except Exception:
                baseline_prediction = None

    # Sort model predictions by test R² (regression) or F1 (classification)
    if bundle["task_type"] == "regression":
        model_predictions.sort(key=lambda x: float(x["metrics"].get("r2_score", -1e9)), reverse=True)
    else:
        model_predictions.sort(key=lambda x: float(x["metrics"].get("f1_score", -1e9)), reverse=True)

    # Local SHAP explanation on the EXACT transformed engineered row
    X_one = preprocessor.transform(df_one)
    if hasattr(X_one, "toarray"):
        X_one = X_one.toarray()
    X_one = np.asarray(X_one, dtype=float)

    X_bg_trans = preprocessor.transform(X_bg)
    if hasattr(X_bg_trans, "toarray"):
        X_bg_trans = X_bg_trans.toarray()
    X_bg_trans = np.asarray(X_bg_trans, dtype=float)

    method_used = "shap"
    base_value = 0.0
    local_vals: np.ndarray

    try:
        import shap

        if hasattr(model, "estimators_") or model.__class__.__name__.startswith("DecisionTree"):
            explainer = shap.TreeExplainer(model)
            sv = explainer.shap_values(X_one)
            ev = explainer.expected_value
            if isinstance(ev, (list, np.ndarray)):
                ev_arr = np.asarray(ev).flatten()
                base_value = float(ev_arr[1] if len(ev_arr) == 2 else ev_arr[0])
            else:
                base_value = float(ev)
        elif hasattr(model, "coef_"):
            explainer = shap.LinearExplainer(model, X_bg_trans[:40])
            sv = explainer.shap_values(X_one)
            ev = explainer.expected_value
            if isinstance(ev, (list, np.ndarray)):
                ev_arr = np.asarray(ev).flatten()
                base_value = float(ev_arr[1] if len(ev_arr) == 2 else ev_arr[0])
            else:
                base_value = float(ev)
        else:
            explainer = shap.KernelExplainer(model.predict, X_bg_trans[:15])
            sv = explainer.shap_values(X_one)
            base_value = float(np.mean(explainer.expected_value))

        local_vals = _normalize_shap_values(sv, X_one.shape[1])[0]
    except Exception:
        method_used = "contribution-fallback"
        diff = X_one[0] - np.mean(X_bg_trans, axis=0)
        if hasattr(model, "coef_"):
            coef = np.asarray(model.coef_)
            if coef.ndim > 1:
                coef = coef[1] if coef.shape[0] == 2 else np.mean(coef, axis=0)
            local_vals = diff * coef
        elif hasattr(model, "feature_importances_"):
            local_vals = diff * np.asarray(model.feature_importances_)
        else:
            local_vals = np.zeros(X_one.shape[1])

    contributions = [
        {
            "feature": str(name),
            "shap_value": round(float(val), 4),
            "abs_value": round(float(abs(val)), 4),
            "direction": "increases" if val >= 0 else "decreases",
        }
        for name, val in zip(feature_names, local_vals)
    ]
    contributions.sort(key=lambda x: x["abs_value"], reverse=True)

    # Build a plain-English human-readable explanation strictly from real prediction, probabilities, SHAP & inputs
    top_pos = [c for c in contributions if c["shap_value"] > 0][:2]
    top_neg = [c for c in contributions if c["shap_value"] < 0][:2]
    driver_parts: List[str] = []
    if top_pos:
        driver_parts.append("pushed up by " + ", ".join(f"{c['feature']} ({c['shap_value']:+.4f})" for c in top_pos))
    if top_neg:
        driver_parts.append("pulled down by " + ", ".join(f"{c['feature']} ({c['shap_value']:+.4f})" for c in top_neg))
    drivers_sentence = (" Key drivers: " + "; ".join(driver_parts) + ".") if driver_parts else ""

    confidence_level: Optional[str] = None
    confidence_pct: Optional[float] = None
    if bundle["task_type"] == "classification" and probabilities:
        sorted_probs = sorted(probabilities.items(), key=lambda kv: kv[1], reverse=True)
        top_cls, top_p = sorted_probs[0]
        confidence_pct = round(top_p * 100, 1)
        confidence_level = "High" if top_p >= 0.75 else "Moderate" if top_p >= 0.5 else "Low"
        runner_text = ""
        if len(sorted_probs) > 1:
            r_cls, r_p = sorted_probs[1]
            margin = round((top_p - r_p) * 100, 1)
            runner_text = f" Runner-up is '{r_cls}' at {round(r_p * 100, 1)}% (margin: {margin}%)."
            if margin < 15 or top_p < 0.55:
                runner_text += " Note: this is a close/uncertain prediction — the input features only weakly separate these classes."
        explanation_text = (
            f"The model predicts {bundle['target_column']} = '{top_cls}' with {confidence_pct}% confidence ({confidence_level})."
            f"{runner_text}{drivers_sentence}"
        )
    elif bundle["task_type"] == "regression":
        diff = float(prediction_label) - float(base_value)
        direction = "above" if diff >= 0 else "below"
        explanation_text = (
            f"The model predicts {bundle['target_column']} = {float(prediction_label):,.2f}, "
            f"which is {abs(diff):,.2f} {direction} the baseline average ({float(base_value):,.2f})."
            f"{drivers_sentence}"
        )
    else:
        explanation_text = f"Predicted {bundle['target_column']} = {prediction_label}.{drivers_sentence}"

    return {
        "prediction": prediction_label,
        "probabilities": probabilities,
        "confidence_level": confidence_level,
        "confidence_pct": confidence_pct,
        "explanation_text": explanation_text,
        "base_value": round(base_value, 4),
        "method": method_used,
        "contributions": contributions[:12],
        "input_used": row_dict,
        "model_predictions": model_predictions,
        "baseline_prediction": baseline_prediction,
        "best_model_name": bundle.get("best_model_name"),
    }
