import { expect, test } from "@playwright/test";

const DOCUMENT = `Annual recurring revenue reached 840,000 dollars with 11 paying customers.
Net revenue retention was 117 percent. Gross margin is 58 percent.`;

test("a firm takes a company from first look to a closed deal", async ({ page }) => {
  const problems: string[] = [];
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("dialog", (dialog) => dialog.accept());
  const nav = async (name: string) => {
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name }).click();
    await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  };
  const tab = (name: string) => page.getByRole("tab", { name }).click();
  const shot = (name: string) => process.env.SHOTS ? page.screenshot({ path: `${process.env.SHOTS}/${name}.png`, fullPage: true }) : null;

  await page.goto("/");
  await shot("landing");
  await page.getByRole("link", { name: "Create your firm" }).click();
  await page.getByLabel("Your name").fill("Ada Partner");
  await page.getByLabel("Firm name").fill("Ada Capital");
  await page.getByLabel("Work email").fill(`ada-${Date.now()}@example.com`);
  await page.getByLabel("Password (10 characters or more)").fill("correct horse battery");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();

  await nav("Settings");
  await page.getByLabel("IC quorum").fill("1");
  await page.getByLabel("Sectors (comma separated)").fill("Fintech");
  await page.getByRole("button", { name: "Save thesis" }).click();

  await nav("Companies");
  await page.getByLabel("Name", { exact: true }).fill("Ledgerline");
  await page.getByLabel("Sector").fill("Fintech");
  await page.getByRole("button", { name: "Add company" }).click();
  await page.getByRole("link", { name: /Ledgerline/ }).click();
  await expect(page.getByText("Fits thesis")).toBeVisible();

  await tab("Data room");
  await page.getByLabel("Upload PDF, TXT, MD or CSV").setInputFiles({ name: "room.txt", mimeType: "text/plain", buffer: Buffer.from(DOCUMENT) });
  await expect(page.getByText("indexed", { exact: true })).toBeVisible({ timeout: 15_000 });

  await tab("Analysis");
  await page.getByRole("button", { name: "Run analysis" }).click();
  await expect(page.getByText("Not scored").first()).toBeVisible({ timeout: 30_000 });
  await shot("analysis");

  await tab("Copilot");
  await page.getByLabel("Question").fill("What is the gross margin?");
  await page.getByRole("button", { name: "Ask" }).click();
  await expect(page.getByText("[1] room.txt")).toBeVisible();

  await tab("Diligence");
  await page.getByRole("button", { name: "Add standard checklist" }).click();
  await page.getByLabel("Status of Customer reference calls").selectOption("Passed");
  await expect(page.getByLabel("Status of Customer reference calls")).toHaveValue("Passed");

  await tab("Numbers");
  await page.getByLabel("Metric").selectOption("arr");
  await page.getByLabel("Value", { exact: true }).fill("840000");
  await page.getByLabel("As of").fill("2026-06-30");
  await page.getByRole("button", { name: "Record metric" }).click();
  await expect(page.getByRole("cell", { name: "$840K" })).toBeVisible();
  await page.getByLabel("Amount (USD)").fill("500000");
  await page.getByLabel("Date", { exact: true }).fill("2025-01-15");
  await page.getByRole("button", { name: "Book" }).click();
  await expect(page.getByText("1.00x")).toBeVisible();

  await nav("Pipeline");
  await page.getByLabel("Company").selectOption({ label: "Ledgerline" });
  await page.getByLabel("Cheque (USD)").fill("500000");
  await page.getByRole("button", { name: "Add deal" }).click();
  await page.getByLabel("Stage of Ledgerline").selectOption("Closed");
  await expect(page.getByRole("alert").filter({ hasText: "has not approved" })).toBeVisible();
  await shot("pipeline");

  await page.getByRole("link", { name: "Ledgerline" }).click();
  await tab("Committee");
  await page.getByRole("button", { name: "Save vote" }).click();
  await expect(page.getByText("Approved", { exact: true })).toBeVisible();
  await nav("Pipeline");
  await page.getByLabel("Stage of Ledgerline").selectOption("Closed");
  await expect(page.getByRole("region", { name: "Closed" }).getByRole("link", { name: "Ledgerline" })).toBeVisible();

  await nav("Tasks");
  await page.getByLabel("Title").fill("Send the welcome note");
  await page.getByRole("button", { name: "Create task" }).click();
  await expect(page.getByText("Send the welcome note")).toBeVisible();

  await nav("Memos");
  await page.getByRole("link", { name: /Ledgerline/ }).click();
  await expect(page.getByRole("button", { name: "Download memo" })).toBeVisible();
  await nav("Portfolio");
  await expect(page.getByRole("link", { name: "Ledgerline" })).toBeVisible();
  await shot("portfolio");
  await nav("Settings");
  await page.getByRole("button", { name: "Verify integrity" }).click();
  await expect(page.getByText(/^Intact: \d+ entries/)).toBeVisible();
  await nav("Overview");
  await expect(page.getByText("Companies tracked")).toBeVisible();
  await shot("overview");

  await page.setViewportSize({ width: 390, height: 844 });
  await shot("mobile");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in to VentureLens" })).toBeVisible();
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login$/);
  expect(problems).toEqual([]);
});
