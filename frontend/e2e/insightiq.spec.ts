import { expect, test } from "@playwright/test";

const API_BASE = (process.env.E2E_API_URL || "http://localhost:8000").replace(/\/$/, "");

function buildSyntheticSalesCsv(): Buffer {
  const categories = ["Electronics", "Apparel", "Home", "Books", "Grocery"];
  const rows: string[] = [
    "order_id,order_date,product_category,quantity,unit_price_inr,sales_amount_inr",
  ];

  for (let i = 1; i <= 40; i++) {
    const orderId = `ORD-${String(i).padStart(4, "0")}`;
    const month = String(((i - 1) % 12) + 1).padStart(2, "0");
    const day = String(((i * 3) % 28) + 1).padStart(2, "0");
    const orderDate = `2025-${month}-${day}`;
    const category = categories[i % categories.length];
    const quantity = (i % 7) + 1;
    const unitPrice = 150 + (i % 9) * 125;
    const salesAmount = quantity * unitPrice;
    // Include one missing category cell to exercise preprocessing imputation
    const catValue = i === 10 ? "" : category;
    rows.push(`${orderId},${orderDate},${catValue},${quantity},${unitPrice},${salesAmount}`);
  }

  // Include one duplicate row to exercise duplicate removal
  rows.push(rows[1]);

  return Buffer.from(rows.join("\n"), "utf-8");
}

test.describe("InsightIQ AI End-to-End Suite", () => {
  test("unauthenticated /api/datasets only returns sample datasets", async ({ request }) => {
    const res = await request.get(`${API_BASE}/api/datasets`);
    expect(res.ok()).toBeTruthy();
    const datasets = (await res.json()) as Array<{ is_sample?: boolean; owner_id?: string | null }>;
    expect(Array.isArray(datasets)).toBeTruthy();
    for (const ds of datasets) {
      expect(ds.is_sample).toBe(true);
    }
  });

  test("first-time visitor auth UX: header CTAs, datasets banner, upload prompt, and sample access", async ({
    page,
  }) => {
    await page.goto("/");

    // Top-right header displays Sign In and Get Started
    const header = page.locator("header");
    await expect(header.getByRole("button", { name: "Sign In" })).toBeVisible();
    await expect(header.getByRole("button", { name: "Get Started" })).toBeVisible();

    // Header Get Started opens AuthModal directly in register mode
    await header.getByRole("button", { name: "Get Started" }).click();
    await expect(page.getByRole("heading", { name: "Create your account" })).toBeVisible();
    await page.getByRole("button", { name: "Close dialog" }).click();
    await expect(page.getByRole("heading", { name: "Create your account" })).toBeHidden();

    // Navigate to Datasets page while logged out
    await page.locator("nav").getByRole("link", { name: "Datasets", exact: true }).click();
    await expect(page).toHaveURL(/\/datasets$/);

    // Friendly informational banner replaces red auth error
    await expect(page.getByText("Want to upload your own dataset?")).toBeVisible();
    await expect(
      page.getByText("Sign in or create a free account to upload, save and manage your datasets.")
    ).toBeVisible();
    await expect(page.getByText("Authentication required to upload datasets.")).toBeHidden();

    // Clicking Create Free Account opens modal in register mode
    await page.getByRole("button", { name: "Create Free Account" }).click();
    await expect(page.getByRole("heading", { name: "Create your account" })).toBeVisible();
    await page.getByRole("button", { name: "Close dialog" }).click();

    // Clicking the upload dropzone opens Sign In modal instead of failing with 401
    await page.getByRole("button", { name: "Sign in to upload a dataset file" }).click();
    await expect(page.getByRole("heading", { name: "Sign in to InsightIQ AI" })).toBeVisible();
    await page.getByRole("button", { name: "Close dialog" }).click();

    // Public sample dataset preview stays accessible without authentication
    await expect(page.getByRole("heading", { name: /Data Preview/ })).toBeVisible();
  });

  test("full user journey: register -> upload -> preprocess -> EDA -> ML -> SHAP -> analyst -> cleanup", async ({
    page,
    request,
  }) => {
    const timestamp = Date.now();
    const email = `e2e_${timestamp}@example.com`;
    const password = `E2eStrong!${timestamp}`;
    const fullName = `E2E Tester ${timestamp}`;
    const createdDatasetIds: string[] = [];
    let authToken = "";

    try {
      // 1. Landing page loads with InsightIQ AI title, workflow links, and API status badge
      await page.goto("/");
      await expect(page.getByText("InsightIQ AI").first()).toBeVisible();
      await expect(page.getByText("Complete Data Analysis Lifecycle")).toBeVisible();
      await expect(page.getByText("1. Dataset Hub")).toBeVisible();
      await expect(page.getByText("2. Automated Preprocessing")).toBeVisible();
      await expect(page.getByText("3. Automated EDA & Charts")).toBeVisible();
      await expect(page.getByText("4. Integrated ML Studio")).toBeVisible();
      await expect(page.getByText("5. Explainable AI (SHAP)")).toBeVisible();
      await expect(page.getByText("6. Natural-Language AI Analyst")).toBeVisible();
      await expect(page.getByText("API Status")).toBeVisible();

      // 2. Register a new isolated account via Auth modal
      await page.getByRole("button", { name: "Sign In / Register" }).click();
      await expect(page.getByRole("heading", { name: "Sign in to InsightIQ AI" })).toBeVisible();
      await page.getByRole("button", { name: "Create an account" }).click();
      await expect(page.getByRole("heading", { name: "Create your account" })).toBeVisible();

      await page.getByPlaceholder("Alex Rivera").fill(fullName);
      await page.getByPlaceholder("you@company.com").fill(email);
      await page.getByPlaceholder("At least 12 characters").fill(password);

      const [registerRes] = await Promise.all([
        page.waitForResponse(
          (r) => r.url().includes("/api/auth/register") && r.request().method() === "POST"
        ),
        page.getByRole("button", { name: "Create Account" }).click(),
      ]);
      expect(registerRes.ok()).toBeTruthy();
      const registerBody = (await registerRes.json()) as { access_token: string };
      authToken = registerBody.access_token;

      await expect(page.getByText(email)).toBeVisible();

      // 3. Navigate to /datasets and upload synthetic sales CSV
      await page.locator("nav").getByRole("link", { name: "Datasets", exact: true }).click();
      await expect(page).toHaveURL(/\/datasets$/);
      await expect(page.getByRole("heading", { name: "Dataset Hub" })).toBeVisible();

      const csvBuffer = buildSyntheticSalesCsv();
      const [uploadRes] = await Promise.all([
        page.waitForResponse(
          (r) => r.url().includes("/api/datasets/upload") && r.request().method() === "POST"
        ),
        page.locator('input[type="file"]').setInputFiles({
          name: `e2e_sales_${timestamp}.csv`,
          mimeType: "text/csv",
          buffer: csvBuffer,
        }),
      ]);
      expect(uploadRes.ok()).toBeTruthy();
      const uploadedDataset = (await uploadRes.json()) as { id: string; name: string };
      createdDatasetIds.push(uploadedDataset.id);

      await expect(page.getByRole("heading", { name: /Data Preview/ })).toBeVisible();
      await expect(page.getByRole("columnheader", { name: "sales_amount_inr" })).toBeVisible();
      await expect(page.getByRole("cell", { name: "ORD-0001" }).first()).toBeVisible();

      // 4. Navigate to /preprocess and run automated preprocessing (save as new cleaned version)
      await page.locator("nav").getByRole("link", { name: "Preprocessing", exact: true }).click();
      await expect(page).toHaveURL(/\/preprocess$/);
      await expect(
        page.getByRole("heading", { name: "Automated Data Preprocessing Studio" })
      ).toBeVisible();

      const [preprocessRes] = await Promise.all([
        page.waitForResponse(
          (r) => r.url().includes(`/api/preprocess/${uploadedDataset.id}`) && r.request().method() === "POST"
        ),
        page.getByRole("button", { name: "Run Automated Preprocessing" }).click(),
      ]);
      expect(preprocessRes.ok()).toBeTruthy();
      const preprocessBody = (await preprocessRes.json()) as { output_dataset_id: string };
      if (
        preprocessBody.output_dataset_id &&
        preprocessBody.output_dataset_id !== uploadedDataset.id
      ) {
        createdDatasetIds.push(preprocessBody.output_dataset_id);
      }

      await expect(page.getByText(/Preprocessing Complete/)).toBeVisible();

      // 5. Navigate to /eda and confirm KPIs, insights, and interactive chart builder render cleanly
      await page.locator("nav").getByRole("link", { name: "EDA & Charts", exact: true }).click();
      await expect(page).toHaveURL(/\/eda$/);
      await expect(
        page.getByRole("heading", { name: "Automated EDA & Interactive Visualizations" })
      ).toBeVisible();
      await expect(page.getByText("Data Quality Score")).toBeVisible();
      await expect(page.getByRole("heading", { name: "Automated Insights" })).toBeVisible();
      await expect(
        page.getByRole("heading", { name: "Interactive Trend & Chart Builder" })
      ).toBeVisible();

      // 6. Navigate to /ml-studio, train Regression model on sales_amount_inr
      await page.locator("nav").getByRole("link", { name: "ML Studio", exact: true }).click();
      await expect(page).toHaveURL(/\/ml-studio$/);
      await expect(page.getByRole("heading", { name: "Integrated ML Studio" })).toBeVisible();

      const selects = page.locator("form select");
      await selects.nth(0).selectOption("regression");
      await selects.nth(1).selectOption("sales_amount_inr");

      const [trainRes] = await Promise.all([
        page.waitForResponse(
          (r) => r.url().includes("/api/ml/") && r.url().includes("/train") && r.request().method() === "POST"
        ),
        page.getByRole("button", { name: "Train & Compare" }).click(),
      ]);
      expect(trainRes.ok()).toBeTruthy();

      await expect(
        page.getByRole("heading", { name: "Model Evaluation Comparison" })
      ).toBeVisible();
      await expect(page.getByText(/Excluded IDs:/)).toBeVisible();
      await expect(page.locator("strong", { hasText: "order_id" })).toBeVisible();

      // 7. Navigate to /explainability, confirm global SHAP chart, run What-If predictor
      await page.locator("nav").getByRole("link", { name: "Explainable AI", exact: true }).click();
      await expect(page).toHaveURL(/\/explainability$/);
      await expect(page.getByRole("heading", { name: "Explainable AI (SHAP)" })).toBeVisible();
      await expect(
        page.getByRole("heading", { name: "Global Feature Impact (Mean |SHAP Value|)" })
      ).toBeVisible();

      const [predictRes] = await Promise.all([
        page.waitForResponse(
          (r) => r.url().includes("/api/ml/runs/") && r.url().includes("/predict") && r.request().method() === "POST"
        ),
        page.getByRole("button", { name: "Predict & Explain Locally" }).click(),
      ]);
      expect(predictRes.ok()).toBeTruthy();

      await expect(page.getByText("Why this prediction?")).toBeVisible();
      await expect(
        page.getByRole("heading", { name: /All-Model Prediction Comparison/ })
      ).toBeVisible();

      // 8. Navigate to /analyst, send "hi", and confirm built-in conversational reply renders
      await page.locator("nav").getByRole("link", { name: "AI Analyst", exact: true }).click();
      await expect(page).toHaveURL(/\/analyst$/);
      await expect(
        page.getByRole("heading", { name: "Natural-Language AI Analyst" })
      ).toBeVisible();

      const chatInput = page.getByPlaceholder(
        "Ask about patterns, missing values, column stats, or ML predictions..."
      );
      await chatInput.fill("hi");

      const [assistantRes] = await Promise.all([
        page.waitForResponse(
          (r) => r.url().includes("/api/assistant/query") && r.request().method() === "POST"
        ),
        chatInput.press("Enter"),
      ]);
      expect(assistantRes.ok()).toBeTruthy();

      await expect(page.getByText(/your built-in data analyst/i)).toBeVisible();
      await expect(page.getByText("Powered by built-in")).toBeVisible();
    } finally {
      // 9. Clean up temporary uploaded test datasets via API DELETE
      if (authToken && createdDatasetIds.length > 0) {
        for (const dsId of createdDatasetIds) {
          await request.delete(`${API_BASE}/api/datasets/${dsId}`, {
            headers: { Authorization: `Bearer ${authToken}` },
          });
        }
      }
    }
  });
});
