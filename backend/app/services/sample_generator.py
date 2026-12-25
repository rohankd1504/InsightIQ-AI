from pathlib import Path
import numpy as np
import pandas as pd
from app.config import settings


def ensure_sample_datasets() -> list[dict]:
    """Generate 3 realistic built-in sample datasets so users can explore InsightIQ AI immediately."""
    sample_dir = settings.storage_path / "datasets" / "samples"
    sample_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)

    catalog = []

    # 1. Customer Churn (Classification)
    churn_path = sample_dir / "customer_churn.csv"
    if not churn_path.exists():
        n = 600
        tenure = rng.integers(1, 72, size=n)
        monthly_charges = np.round(rng.uniform(25, 120, size=n), 2)
        contract = rng.choice(["Month-to-month", "One year", "Two year"], size=n, p=[0.55, 0.25, 0.20])
        internet = rng.choice(["Fiber optic", "DSL", "None"], size=n, p=[0.48, 0.34, 0.18])
        support_tickets = rng.poisson(2.1, size=n)
        satisfaction = np.round(np.clip(rng.normal(3.3, 1.05, size=n), 1, 5), 1)
        payment = rng.choice(["Electronic check", "Credit card", "Bank transfer", "Mailed check"], size=n)
        total_charges = np.round(tenure * monthly_charges + rng.normal(0, 40, size=n), 2)
        total_charges = np.maximum(total_charges, monthly_charges)

        logit = (
            -1.4
            + (contract == "Month-to-month") * 1.35
            + (contract == "Two year") * -1.2
            + (monthly_charges - 65) * 0.025
            - tenure * 0.032
            + support_tickets * 0.38
            - (satisfaction - 3.0) * 0.7
            + (internet == "Fiber optic") * 0.45
        )
        prob = 1 / (1 + np.exp(-logit))
        churn = np.where(rng.random(size=n) < prob, "Yes", "No")

        df = pd.DataFrame({
            "tenure_months": tenure,
            "monthly_charges": monthly_charges,
            "total_charges": total_charges,
            "contract_type": contract,
            "internet_service": internet,
            "payment_method": payment,
            "support_tickets": support_tickets,
            "satisfaction_score": satisfaction,
            "churn": churn,
        })
        # Inject realistic missing values & a few duplicates so automated cleaning can shine
        miss_idx = rng.choice(n, size=24, replace=False)
        df.loc[miss_idx[:12], "total_charges"] = np.nan
        df.loc[miss_idx[12:18], "satisfaction_score"] = np.nan
        df.loc[miss_idx[18:], "internet_service"] = np.nan
        df = pd.concat([df, df.iloc[:5]], ignore_index=True)
        df.to_csv(churn_path, index=False)

    catalog.append({
        "key": "customer_churn",
        "name": "Customer Churn Analytics",
        "description": "605 telecom customer records with tenure, charges, contract type, and churn label (Classification).",
        "filename": "customer_churn.csv",
        "path": str(churn_path),
        "recommended_task": "classification",
        "recommended_target": "churn",
    })

    # 2. Housing Prices (Regression)
    housing_path = sample_dir / "housing_prices.csv"
    if not housing_path.exists():
        n = 500
        sqft = np.round(rng.normal(2000, 620, size=n).clip(650, 4800))
        bedrooms = rng.integers(1, 6, size=n)
        bathrooms = np.round(np.clip(bedrooms * 0.75 + rng.normal(0.3, 0.4, size=n), 1, 5), 1)
        age = rng.integers(0, 65, size=n)
        neighborhood = rng.choice(["Downtown", "Suburbs", "Waterfront", "University", "Industrial"], size=n, p=[0.22, 0.34, 0.14, 0.18, 0.12])
        nb_mult = {"Downtown": 1.25, "Suburbs": 1.0, "Waterfront": 1.55, "University": 0.92, "Industrial": 0.72}
        mult = np.array([nb_mult[x] for x in neighborhood])
        school_rating = np.round(np.clip(rng.normal(6.8, 1.8, size=n), 1, 10), 1)
        garage_spaces = rng.choice([0, 1, 2, 3], size=n, p=[0.12, 0.28, 0.48, 0.12])

        price = (
            (sqft * 155 + bedrooms * 18000 + bathrooms * 24000 + school_rating * 19000 + garage_spaces * 14000 - age * 1850)
            * mult
            + rng.normal(0, 28000, size=n)
        )
        price = np.round(np.maximum(price, 75000), -2)

        df = pd.DataFrame({
            "square_feet": sqft,
            "bedrooms": bedrooms,
            "bathrooms": bathrooms,
            "house_age": age,
            "neighborhood": neighborhood,
            "school_rating": school_rating,
            "garage_spaces": garage_spaces,
            "price": price,
        })
        miss_idx = rng.choice(n, size=18, replace=False)
        df.loc[miss_idx[:10], "school_rating"] = np.nan
        df.loc[miss_idx[10:], "bathrooms"] = np.nan
        df.to_csv(housing_path, index=False)

    catalog.append({
        "key": "housing_prices",
        "name": "Real Estate Housing Prices",
        "description": "500 property listings with size, rooms, neighborhood, school ratings, and sale price (Regression).",
        "filename": "housing_prices.csv",
        "path": str(housing_path),
        "recommended_task": "regression",
        "recommended_target": "price",
    })

    # 3. Retail Customer Segmentation (Clustering)
    retail_path = sample_dir / "retail_segments.csv"
    if not retail_path.exists():
        n = 420
        g1 = np.column_stack([rng.normal(28, 5, 140), rng.normal(82, 10, 140), rng.normal(18, 4, 140), rng.normal(75, 12, 140)])
        g2 = np.column_stack([rng.normal(52, 8, 140), rng.normal(42, 9, 140), rng.normal(6, 2.5, 140), rng.normal(28, 10, 140)])
        g3 = np.column_stack([rng.normal(38, 7, 140), rng.normal(118, 15, 140), rng.normal(11, 3, 140), rng.normal(52, 11, 140)])
        data = np.vstack([g1, g2, g3])
        rng.shuffle(data)

        df = pd.DataFrame({
            "age": np.round(np.clip(data[:, 0], 18, 78)).astype(int),
            "annual_income_k": np.round(np.clip(data[:, 1], 15, 180), 1),
            "orders_per_year": np.round(np.clip(data[:, 2], 1, 35)).astype(int),
            "spending_score": np.round(np.clip(data[:, 3], 1, 100), 1),
            "region": rng.choice(["North", "South", "East", "West"], size=n),
        })
        df.to_csv(retail_path, index=False)

    catalog.append({
        "key": "retail_segments",
        "name": "Retail Customer Segments",
        "description": "420 shopper profiles with income, order frequency, and spending score (Clustering).",
        "filename": "retail_segments.csv",
        "path": str(retail_path),
        "recommended_task": "clustering",
        "recommended_target": None,
    })

    return catalog
