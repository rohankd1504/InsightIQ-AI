from typing import Any, Dict, List, Optional
import httpx
import numpy as np
import pandas as pd

from app.config import settings
from app.services.eda_service import compute_eda


def _build_dataset_context(
    df: pd.DataFrame,
    dataset_name: str,
    latest_ml_summary: Optional[Dict[str, Any]] = None,
    eda_data: Optional[Dict[str, Any]] = None,
) -> str:
    eda = eda_data if eda_data is not None else compute_eda(df)
    ov = eda["overview"]
    lines = [
        f"Dataset: {dataset_name}",
        f"Rows: {ov['row_count']}, Columns: {ov['column_count']}, Quality Score: {ov['quality_score']}/100",
        f"Missing cells: {ov['total_missing']} ({ov['missing_pct']}%), Duplicate rows: {ov['duplicate_rows']}",
        "Columns:",
    ]
    for col in eda["columns"][:20]:
        if col["inferred_type"] in ("numeric", "binary") and "mean" in col:
            lines.append(
                f"  - {col['name']} (numeric): mean={col['mean']}, median={col['median']}, min={col['min']}, max={col['max']}, missing={col['missing_count']}, outliers={col.get('outlier_count', 0)}"
            )
        else:
            top = ", ".join(f"{t['label']} ({t['pct']}%)" for t in col.get("top_values", [])[:3])
            lines.append(f"  - {col['name']} ({col['inferred_type']}): unique={col['unique_count']}, missing={col['missing_count']}, top=[{top}]")

    if eda["correlation"]["top_pairs"]:
        lines.append("Top Correlations:")
        for p in eda["correlation"]["top_pairs"][:5]:
            lines.append(f"  - {p['col_a']} vs {p['col_b']}: r={p['correlation']} ({p['strength']})")

    if latest_ml_summary:
        lines.append(
            f"Latest ML Run: task={latest_ml_summary.get('task_type')}, target={latest_ml_summary.get('target_column')}, best_model={latest_ml_summary.get('best_model_name')}, metrics={latest_ml_summary.get('best_metrics')}"
        )
        top_feats = latest_ml_summary.get("feature_importance", [])[:5]
        if top_feats:
            lines.append("Top ML Features: " + ", ".join(f"{f['feature']} ({round(f['importance']*100,1)}%)" for f in top_feats))

    return "\n".join(lines)


def _builtin_analyst_answer(
    df: pd.DataFrame,
    dataset_name: str,
    question: str,
    latest_ml_summary: Optional[Dict[str, Any]] = None,
    eda_data: Optional[Dict[str, Any]] = None,
) -> str:
    """Smart deterministic fallback analyst that computes real statistics directly from the dataframe."""
    q = question.strip().lower()
    eda = eda_data if eda_data is not None else compute_eda(df)
    ov = eda["overview"]
    cols = eda["columns"]

    # Check if user mentions a specific column
    mentioned_cols = [c for c in cols if c["name"].lower() in q or c["name"].lower().replace("_", " ") in q]

    # Friendly greeting / help intent
    greeting_words = {"hi", "hello", "hey", "hii", "yo", "sup", "good morning", "good afternoon", "good evening"}
    if q.strip("!.?, ") in greeting_words or (len(q) <= 18 and any(q.startswith(w + " ") for w in ("hi", "hello", "hey"))):
        sample_cols = [c["name"] for c in cols[:3]]
        col_hint = f"`{sample_cols[0]}`" if sample_cols else "a column"
        return "\n".join([
            f"Hi! I'm **InsightIQ AI**, your built-in data analyst for **{dataset_name}** ({ov['row_count']:,} rows × {ov['column_count']} columns, quality score **{ov['quality_score']}/100**).",
            "",
            "What would you like to explore? For example, you can ask:",
            "- *Give me an executive summary of this dataset*",
            "- *Are there any missing values, duplicates, or outliers?*",
            "- *Which columns have the strongest correlations?*",
            f"- *Tell me about {col_hint}*",
            "- *Recommend an ML model for this dataset*",
        ])

    if any(k in q for k in ["thank", "thanks", "thx"]):
        return f"You're welcome! Let me know if you want to dig deeper into **{dataset_name}** or run a model in **ML Studio**."

    if any(k in q for k in ["help", "what can you do", "who are you"]):
        return "\n".join([
            f"### What I Can Analyze — {dataset_name}",
            "I compute live answers directly from your dataset using Pandas and your latest ML Studio runs:",
            "- **Executive Summary:** row/column overview, quality score, and key findings",
            "- **Data Quality:** missing cells, duplicate rows, and IQR outliers",
            "- **Correlations:** strongest positive and negative linear relationships",
            "- **Column Deep Dive:** mean, median, std, min/max, or top categories for any column name",
            "- **ML Insights:** best trained model metrics, feature importance, or task recommendations",
        ])

    if any(k in q for k in ["missing", "null", "clean", "quality", "duplicate", "outlier"]):
        miss_cols = sorted([c for c in cols if c["missing_count"] > 0], key=lambda c: c["missing_count"], reverse=True)
        out = [
            f"### Data Quality Report — {dataset_name}",
            f"- **Overall Quality Score:** {ov['quality_score']} / 100",
            f"- **Missing Values:** {ov['total_missing']:,} cells ({ov['missing_pct']}% of total)",
            f"- **Duplicate Rows:** {ov['duplicate_rows']:,}",
        ]
        if miss_cols:
            out.append("\n**Columns with missing values:**")
            for c in miss_cols[:6]:
                out.append(f"- `{c['name']}`: {c['missing_count']} missing ({c['missing_pct']}%)")
        else:
            out.append("\nNo missing values detected across any column.")
        out_cols = [c for c in cols if c.get("outlier_count", 0) > 0]
        if out_cols:
            out.append("\n**IQR Outliers detected:**")
            for c in sorted(out_cols, key=lambda x: x["outlier_count"], reverse=True)[:5]:
                out.append(f"- `{c['name']}`: {c['outlier_count']} outliers")
        out.append("\n*Tip: Head to the **Preprocess** tab to automatically deduplicate, impute missing values, and clip/remove outliers.*")
        return "\n".join(out)

    if any(k in q for k in ["correlat", "relationship", "pattern", "connect", "linked", "driver"]):
        pairs = eda["correlation"]["top_pairs"]
        if not pairs:
            return "There are fewer than 2 numeric columns in this dataset, so Pearson correlations cannot be computed."
        out = [f"### Key Correlations & Patterns — {dataset_name}"]
        for p in pairs[:6]:
            sign = "positive" if p["correlation"] >= 0 else "negative"
            out.append(f"- **`{p['col_a']}` ↔ `{p['col_b']}`**: r = `{p['correlation']}` ({p['strength']} {sign} relationship)")
        return "\n".join(out)

    if any(k in q for k in ["model", "ml", "predict", "accuracy", "feature", "shap", "train", "recommend"]):
        if latest_ml_summary:
            metrics = latest_ml_summary.get("best_metrics", {})
            top_f = latest_ml_summary.get("feature_importance", [])[:5]
            out = [
                f"### Latest ML Studio Summary — {dataset_name}",
                f"- **Task:** {latest_ml_summary.get('task_type', '').title()}",
                f"- **Best Model:** `{latest_ml_summary.get('best_model_name')}`",
                f"- **Key Metrics:** " + ", ".join(f"{k}: `{v}`" for k, v in metrics.items() if k != "model"),
            ]
            if top_f:
                out.append("\n**Most influential features:**")
                for f in top_f:
                    out.append(f"- `{f['feature']}`: {round(f['importance'] * 100, 1)}% relative importance")
            out.append("\n*Open **Explainable AI (SHAP)** to inspect global feature directionality and test what-if predictions.*")
            return "\n".join(out)
        # Recommend a task based on columns
        num_c = [c["name"] for c in cols if c["inferred_type"] == "numeric"]
        bin_c = [c["name"] for c in cols if c["unique_count"] == 2]
        out = [
            f"### Recommended ML Workflows — {dataset_name}",
            "No model has been trained on this dataset yet. Here's what I recommend in **ML Studio**:",
        ]
        if bin_c:
            out.append(f"- **Classification:** Predict `{bin_c[0]}` using all other features.")
        if num_c:
            out.append(f"- **Regression:** Predict `{num_c[-1]}` using the remaining attributes.")
        if len(num_c) >= 2:
            out.append(f"- **Clustering:** Segment records across `{', '.join(num_c[:4])}`.")
        return "\n".join(out)

    if mentioned_cols:
        out = [f"### Column Deep Dive — {dataset_name}"]
        for c in mentioned_cols[:3]:
            out.append(f"\n**`{c['name']}`** ({c['inferred_type']}, {c['unique_count']} unique, {c['missing_count']} missing)")
            if "mean" in c:
                out.append(f"- Mean: `{c['mean']}` | Median: `{c['median']}` | Std: `{c['std']}`")
                out.append(f"- Range: `{c['min']}` to `{c['max']}` (IQR: `{c['q25']}` – `{c['q75']}`)")
                if c.get("outlier_count", 0):
                    out.append(f"- Outliers (1.5×IQR): `{c['outlier_count']}`")
            elif c.get("top_values"):
                out.append("- Top values: " + ", ".join(f"`{t['label']}` ({t['pct']}%)" for t in c["top_values"][:5]))
        return "\n".join(out)

    # Default executive summary
    out = [
        f"### Executive Summary — {dataset_name}",
        f"Your dataset has **{ov['row_count']:,} rows** and **{ov['column_count']} columns** ({ov['numeric_count']} numeric, {ov['categorical_count']} categorical/text) with a **data quality score of {ov['quality_score']}/100**.",
        "",
        "**Automated Findings:**",
    ]
    for ins in eda["insights"]:
        out.append(f"- {ins}")
    out.append(
        "\n*Ask me about specific columns, correlations, data quality issues, or ML model recommendations — or configure **Cloudflare Workers AI** (free tier) or an optional OpenAI / Gemini / Anthropic key in **Settings** for free-form LLM reasoning.*"
    )
    return "\n".join(out)


async def answer_question(
    df: pd.DataFrame,
    dataset_name: str,
    question: str,
    provider: str = "builtin",
    api_key: Optional[str] = None,
    cloudflare_account_id: Optional[str] = None,
    model: Optional[str] = None,
    latest_ml_summary: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    eda_data = compute_eda(df)

    if provider == "builtin":
        return {
            "answer": _builtin_analyst_answer(
                df, dataset_name, question, latest_ml_summary, eda_data=eda_data
            ),
            "provider_used": "built-in",
        }

    context = _build_dataset_context(
        df, dataset_name, latest_ml_summary, eda_data=eda_data
    )
    system_prompt = (
        "You are InsightIQ AI, an expert data analyst and ML scientist embedded in an analytics platform. "
        "Answer the user's question clearly and concisely using the dataset profile below. "
        "Cite exact column names and numbers from the context. Format with clean Markdown.\n\n"
        f"{context}"
    )

    # Resolve keys and credentials (Cloudflare Workers AI is the preferred hosted provider)
    cf_account = (cloudflare_account_id if provider in ("cloudflare", "auto") else None) or settings.CLOUDFLARE_ACCOUNT_ID
    cf_token = (api_key if provider == "cloudflare" else None) or settings.CLOUDFLARE_API_TOKEN
    cf_model = (model if provider == "cloudflare" else None) or settings.CLOUDFLARE_AI_MODEL or "@cf/meta/llama-3.1-8b-instruct"

    openai_key = (api_key if provider == "openai" else None) or settings.OPENAI_API_KEY
    gemini_key = (api_key if provider == "gemini" else None) or settings.GEMINI_API_KEY
    anthropic_key = (api_key if provider == "anthropic" else None) or settings.ANTHROPIC_API_KEY

    # Try selected provider (in 'auto' mode, prefer Cloudflare Workers AI first, then OpenAI, Gemini, Anthropic)
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            if (provider == "cloudflare" or provider == "auto") and cf_account and cf_token:
                resp = await client.post(
                    f"https://api.cloudflare.com/client/v4/accounts/{cf_account}/ai/run/{cf_model}",
                    headers={"Authorization": f"Bearer {cf_token}", "Content-Type": "application/json"},
                    json={
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": question},
                        ]
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                result = data.get("result") or {}
                text = result.get("response") or ""
                if not text and isinstance(result.get("choices"), list) and result["choices"]:
                    text = result["choices"][0].get("message", {}).get("content", "")
                if text:
                    return {
                        "answer": text,
                        "provider_used": f"cloudflare ({cf_model})",
                    }

            if (provider == "openai" or provider == "auto") and openai_key:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {openai_key}", "Content-Type": "application/json"},
                    json={
                        "model": model or "gpt-4o-mini",
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": question},
                        ],
                        "temperature": 0.3,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                return {
                    "answer": data["choices"][0]["message"]["content"],
                    "provider_used": f"openai ({model or 'gpt-4o-mini'})",
                }

            if (provider == "gemini" or provider == "auto") and gemini_key:
                gemini_model = model or "gemini-2.0-flash"
                resp = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_model}:generateContent?key={gemini_key}",
                    headers={"Content-Type": "application/json"},
                    json={
                        "contents": [
                            {"role": "user", "parts": [{"text": f"{system_prompt}\n\nUser question: {question}"}]}
                        ],
                        "generationConfig": {"temperature": 0.3},
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                return {"answer": text, "provider_used": f"gemini ({gemini_model})"}

            if (provider == "anthropic" or provider == "auto") and anthropic_key:
                claude_model = model or "claude-3-5-sonnet-20241022"
                resp = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": anthropic_key,
                        "anthropic-version": "2023-06-01",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": claude_model,
                        "max_tokens": 1024,
                        "system": system_prompt,
                        "messages": [{"role": "user", "content": question}],
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                return {"answer": data["content"][0]["text"], "provider_used": f"anthropic ({claude_model})"}
    except Exception as exc:
        # Gracefully fall back to built-in analyst with note
        fallback = _builtin_analyst_answer(
            df, dataset_name, question, latest_ml_summary, eda_data=eda_data
        )
        return {
            "answer": f"> *External LLM call failed ({exc.__class__.__name__}); falling back to the built-in statistical analyst.*\n\n{fallback}",
            "provider_used": "built-in (fallback)",
        }

    return {
        "answer": _builtin_analyst_answer(
            df, dataset_name, question, latest_ml_summary, eda_data=eda_data
        ),
        "provider_used": "built-in",
    }
