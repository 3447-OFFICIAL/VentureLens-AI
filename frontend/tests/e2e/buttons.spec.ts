import { expect, test, type Page } from "@playwright/test";

// The controls the main walk-through does not click.
let visitor = 0;
test.beforeEach(({ context, page }) => {
  page.on("dialog", (dialog) => dialog.accept());
  return context.setExtraHTTPHeaders({ "X-Forwarded-For": `192.0.2.${++visitor}` });
});

const headers = { "X-Requested-With": "e2e" };
const PASSWORD = "correct horse battery";
const DOCUMENT = "Annual recurring revenue reached 840,000 dollars with 11 paying customers. Gross margin is 58 percent.";

async function firm(page: Page) {
  const email = `b-${Date.now()}-${Math.random().toString(36).slice(2)}@example.com`;
  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Bea");
  await page.getByLabel("Firm name").fill("Button Capital");
  await page.getByLabel("Work email").fill(email);
  await page.getByLabel(/Password/).fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
  return email;
}

const post = (page: Page, path: string, data?: object) => page.request.post(`/api/v1${path}`, { headers, data });
const downloads = async (page: Page, click: () => Promise<void>) => {
  const [download] = await Promise.all([page.waitForEvent("download"), click()]);
  return download.suggestedFilename();
};

test("companies can be imported, edited and exported, and documents read, searched and removed", async ({ page }) => {
  await firm(page);
  await page.goto("/dashboard/companies");
  await page.getByLabel(/CSV with a name column/).setInputFiles({
    name: "list.csv", mimeType: "text/csv", buffer: Buffer.from("name;sector\nImported Co;Food\n") });
  await expect(page.getByText("Added 1, skipped 0")).toBeVisible();
  expect(await downloads(page, () => page.getByRole("link", { name: "Export CSV" }).click())).toBe("companies.csv");

  await page.getByRole("link", { name: /Imported Co/ }).click();
  await page.getByLabel("Sector", { exact: true }).fill("Fintech");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();

  await page.getByRole("tab", { name: "Data room" }).click();
  await page.getByLabel("Upload PDF, Word, Excel, CSV or text").setInputFiles({ name: "room.txt", mimeType: "text/plain", buffer: Buffer.from(DOCUMENT) });
  await expect(page.getByText("indexed", { exact: true })).toBeVisible({ timeout: 15_000 });

  await page.getByLabel("Upload PDF, Word, Excel, CSV or text").setInputFiles({ name: "notes.md", mimeType: "text/markdown", buffer: Buffer.from("# Notes\n\nThe team has 4 people.") });
  await expect(page.getByRole("link", { name: "notes.md" })).toBeVisible();
  await expect(page.getByText("indexed", { exact: true })).toHaveCount(2, { timeout: 15_000 });

  await page.goto("/dashboard/search");
  await page.getByLabel("Words to find").fill("gross margin");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page.getByRole("cell", { name: "room.txt" })).toBeVisible();

  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Companies" }).click();
  await page.getByRole("link", { name: /Imported Co/ }).click();
  await page.getByRole("tab", { name: "Data room" }).click();
  await page.getByRole("listitem").filter({ hasText: "room.txt" }).getByRole("button", { name: "Remove" }).click();
  await expect(page.getByRole("link", { name: "room.txt" })).toHaveCount(0);
});

test("reporting link, checklist item, task status, alerts, analytics and pages", async ({ page }) => {
  await firm(page);
  const { id } = await (await post(page, "/companies", { name: "Burner", sector: "Food" })).json();
  await post(page, "/companies", { name: "Other Co", sector: "Health" });
  for (const [name, value] of [["cash", 100], ["monthly_burn", 100]]) {
    await post(page, `/companies/${id}/metrics`, { name, value, as_of: "2025-01-01" });
  }
  for (let i = 0; i < 51; i++) await post(page, "/tasks", { title: `Task ${String(i).padStart(2, "0")}`, due: "2025-01-01" });

  await page.goto(`/dashboard/companies/${id}#numbers`);
  await page.getByRole("button", { name: "New reporting link" }).click();
  await expect(page.getByLabel(/Send this to the company/)).toHaveValue(/\/report#token=/);
  await page.getByRole("button", { name: "Turn off link" }).click();
  await expect(page.getByLabel(/Send this to the company/)).toHaveCount(0);

  await page.getByRole("tab", { name: "Diligence" }).click();
  await page.getByText("Add an item").click();
  await page.getByLabel("Category").fill("Legal");
  await page.getByLabel("What to check").fill("Pending lawsuits");
  await page.getByRole("button", { name: "Add item" }).click();
  await expect(page.getByLabel("Status of Pending lawsuits")).toBeVisible();

  await page.goto("/dashboard/tasks");
  await page.getByRole("combobox", { name: /^Status of Task/ }).first().selectOption("done");
  // Finished tasks move to the end of the list.
  await expect(page.getByText("Task 00", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByText("Page 2")).toBeVisible();
  await expect(page.locator("p.line-through")).toHaveText("Task 00");
  await page.getByRole("button", { name: "Previous" }).click();
  await expect(page.getByText("Page 1")).toBeVisible();

  await page.goto("/dashboard/alerts");
  await page.getByRole("button", { name: /^Runway/ }).click();
  await expect(page.getByRole("main").getByRole("listitem")).toHaveCount(1);

  await page.goto("/dashboard/analytics");
  await page.getByLabel("Sector").selectOption("Food");
  await expect(page.getByRole("cell", { name: "Other Co" })).toHaveCount(0);
  expect(await downloads(page, () => page.getByRole("link", { name: "Export CSV" }).click())).toBe("analytics.csv");
  await page.getByLabel("Figures as known on").fill("2020-01-01");
  await expect(page.getByRole("cell", { name: "$100" })).toHaveCount(0);
});

test("a memo shows its source and downloads", async ({ page }) => {
  await firm(page);
  const { id } = await (await post(page, "/companies", { name: "Memo Co" })).json();
  await page.request.post(`/api/v1/companies/${id}/documents`, {
    headers, multipart: { file: { name: "room.txt", mimeType: "text/plain", buffer: Buffer.from(DOCUMENT) } } });
  await page.goto(`/dashboard/companies/${id}#analysis`);
  await page.getByRole("button", { name: "Run analysis" }).click();
  await expect(page.getByText("Not scored").first()).toBeVisible({ timeout: 30_000 });
  // Without a model key a memo quotes nothing, so put one quote of a real stored passage into the reply.
  const found = await (await post(page, "/search", { query: "gross margin" })).json();
  await page.route("**/api/v1/analyses/*", async (route) => {
    const analysis = await (await route.fetch()).json();
    Object.values<{ claims: object[] }>(analysis.result.findings)[0].claims = [{ claim: "Margin is stated", quote: "Gross margin is 58 percent.",
      filename: "room.txt", page: null, source_type: "company_claim", document_id: "", chunk_id: found.results[0].chunk_id }];
    await route.fulfill({ json: analysis });
  });
  await page.goto("/dashboard/memos");
  await page.getByRole("link", { name: /Memo Co/ }).click();
  await page.getByRole("button", { name: "Show in source" }).first().click();
  await expect(page.locator("mark.marker").first()).toHaveText("Gross margin is 58 percent.");
  expect(await downloads(page, () => page.getByRole("button", { name: "Download memo" }).click())).toMatch(/\.md$/);
});

test("team, password, two-factor, token and CRM controls", async ({ page }) => {
  await firm(page);
  await page.goto("/dashboard/settings");
  const email = `dee-${Date.now()}@example.com`;
  await page.getByLabel("Name", { exact: true }).fill("Dee");
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByRole("button", { name: "Add member" }).click();
  await page.getByRole("button", { name: "Password link" }).click();
  await expect(page.getByLabel(`Password link for ${email} (shown once, works once)`)).toHaveValue(/token=/);
  await page.getByRole("button", { name: "Remove", exact: true }).click();
  await expect(page.getByLabel("Role of Dee")).toHaveCount(0);

  await page.getByLabel("Token name").fill("old script");
  await page.getByRole("button", { name: "Create token" }).click();
  await page.getByRole("button", { name: "Revoke" }).click();
  await expect(page.getByRole("button", { name: "Revoke" })).toHaveCount(0);

  await page.getByLabel("HubSpot access token").fill("not-a-real-token");
  await page.getByRole("button", { name: "Connect HubSpot" }).click();
  await expect(page.getByRole("button", { name: "Disconnect" })).toBeVisible();
  // No real HubSpot is called: the point is that a failed import says so.
  await page.route("**/api/v1/integrations/hubspot/sync", (route) => route.fulfill({ status: 502, json: { detail: "HubSpot did not answer" } }));
  await page.getByRole("button", { name: "Import now" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "HubSpot did not answer" })).toBeVisible();
  await page.getByRole("button", { name: "Disconnect" }).click();
  await expect(page.getByRole("button", { name: "Connect HubSpot" })).toBeVisible();

  await page.goto("/dashboard/account");
  await page.getByLabel("Current password").fill(PASSWORD);
  await page.getByLabel("New password (10 characters or more)").fill("another long passphrase");
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByText("Password changed.")).toBeVisible();

  await page.getByLabel("Your password").fill("another long passphrase");
  await page.getByRole("button", { name: "Set up" }).click();
  await expect(page.getByRole("button", { name: "Turn on" })).toBeVisible();
});

test("forgot password without email set up says what to do, and a broken page offers a retry", async ({ page }) => {
  await page.goto("/forgot");
  await page.getByLabel("Work email").fill("someone@example.com");
  await page.getByRole("button", { name: "Send link" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Email is not set up" })).toBeVisible();

  await firm(page);
  await page.route("**/api/v1/portfolio", (route) => route.fulfill({ json: {} }));  // a shape the page cannot draw
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Portfolio" }).click();
  await expect(page.getByRole("heading", { name: "This page stopped working" })).toBeVisible();
  await page.unroute("**/api/v1/portfolio");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Portfolio" })).toBeVisible();
});
