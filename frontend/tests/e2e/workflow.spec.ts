import { createHmac } from "node:crypto";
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
  await page.getByLabel("Sector", { exact: true }).fill("Fintech");
  await page.getByRole("button", { name: "Add company" }).click();
  await page.getByRole("link", { name: /Ledgerline/ }).click();
  await expect(page.getByText("Fits thesis")).toBeVisible();

  await tab("Data room");
  await page.getByLabel("Upload PDF, Word, Excel, CSV or text").setInputFiles({ name: "room.txt", mimeType: "text/plain", buffer: Buffer.from(DOCUMENT) });
  await expect(page.getByText("indexed", { exact: true })).toBeVisible({ timeout: 15_000 });

  await tab("Analysis");
  await page.getByRole("button", { name: "Run analysis" }).click();
  await expect(page.getByText("Not scored").first()).toBeVisible({ timeout: 30_000 });
  await shot("analysis");
  await page.reload();
  await expect(page.getByRole("tab", { name: "Analysis" })).toHaveAttribute("aria-selected", "true");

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
  for (const path of ["/dashboard", "/dashboard/companies", "/dashboard/pipeline", "/dashboard/settings"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0);
  }
  await page.getByRole("button", { name: "Menu" }).click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in to VentureLens" })).toBeVisible();
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login$/);
  expect(problems).toEqual([]);
});

test("an invited teammate joins and turns on two-factor sign-in", async ({ browser, page }) => {
  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Owner");
  await page.getByLabel("Firm name").fill("Two Factor Capital");
  await page.getByLabel("Work email").fill(`owner-${Date.now()}@example.com`);
  await page.getByLabel("Password (10 characters or more)").fill("correct horse battery");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Settings" }).click();
  const email = `bo-${Date.now()}@example.com`;
  await page.getByLabel("Name", { exact: true }).fill("Bo");
  await page.getByLabel("Email").fill(email);
  await page.getByRole("button", { name: "Add member" }).click();
  const link = await page.getByLabel(/shown once/).inputValue();

  const member = await (await browser.newContext()).newPage();
  await member.goto(link);
  await member.getByLabel("New password (10 characters or more)").fill("teammate password");
  await member.getByRole("button", { name: "Save password" }).click();
  await member.getByRole("link", { name: "Sign in" }).click();
  await member.getByLabel("Work email").fill(email);
  await member.getByLabel("Password", { exact: true }).fill("teammate password");
  await member.getByRole("button", { name: "Sign in" }).click();
  await expect(member.getByRole("heading", { name: "Overview" })).toBeVisible();

  await member.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Account" }).click();
  await member.getByLabel("Your password").fill("teammate password");
  await member.getByRole("button", { name: "Set up" }).click();
  const secret = (await member.locator("p.font-mono").innerText()).trim();
  await member.getByLabel("Code from the app").fill(totp(secret, 0));
  await member.getByRole("button", { name: "Turn on" }).click();
  await expect(member.getByText("Save these recovery codes")).toBeVisible();

  await member.getByRole("button", { name: "Sign out" }).click();
  await member.getByLabel("Work email").fill(email);
  await member.getByLabel("Password", { exact: true }).fill("teammate password");
  await member.getByRole("button", { name: "Sign in" }).click();
  // The code used to enrol cannot be used again, so take the next one.
  await member.getByLabel(/authenticator app/).fill(totp(secret, 1));
  await member.getByRole("button", { name: "Sign in" }).click();
  await expect(member.getByRole("heading", { name: "Overview" })).toBeVisible();
});

test("an admin creates an API token and sees the security and CRM settings", async ({ page, request }) => {
  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Cy");
  await page.getByLabel("Firm name").fill("Cy Capital");
  await page.getByLabel("Work email").fill(`cy-${Date.now()}@example.com`);
  await page.getByLabel(/Password/).fill("correct horse battery");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Settings" }).click();

  // Requiring 2FA without having it yourself is refused.
  await page.getByRole("checkbox", { name: /Require two-factor/ }).click();
  await expect(page.getByRole("alert").filter({ hasText: "your own account first" })).toBeVisible();

  await page.getByLabel("Token name").fill("mail rule");
  await page.getByRole("button", { name: "Create token" }).click();
  const token = await page.getByLabel("New token (shown once)").inputValue();
  // Through the web server, as an outside program would.
  const email = "Subject: hello\r\nFrom: x@nowhere.example\r\n\r\nbody";
  const response = await request.post("/api/v1/inbound/email", {
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "message/rfc822" },
    data: email,
  });
  expect(response.status()).toBe(422); // authenticated, but no company matches

  await expect(page.getByRole("button", { name: "Connect HubSpot" })).toBeVisible();
});

test("a portfolio company sends its numbers through a reporting link", async ({ page, browser }) => {
  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Di");
  await page.getByLabel("Firm name").fill("Di Capital");
  await page.getByLabel("Work email").fill(`di-${Date.now()}@example.com`);
  await page.getByLabel(/Password/).fill("correct horse battery");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
  const created = await page.request.post("/api/v1/companies", { headers: { "X-Requested-With": "e2e" }, data: { name: "Ledgerline" } });
  const { id } = await created.json();
  const link = await page.request.post(`/api/v1/companies/${id}/report-link`, { headers: { "X-Requested-With": "e2e" } });

  const founder = await (await browser.newContext()).newPage();
  await founder.goto((await link.json()).path);
  await expect(founder.getByRole("heading", { name: "Ledgerline" })).toBeVisible();
  await founder.getByLabel("As of").fill("2026-06-30");
  await founder.getByLabel("Cash in the bank (USD)").fill("900000");
  await founder.getByRole("button", { name: "Send numbers" }).click();
  await expect(founder.getByText("Sent. Thank you.")).toBeVisible();

  await page.goto(`/dashboard/companies/${id}`);
  await page.getByRole("tab", { name: /Numbers/ }).or(page.getByRole("button", { name: /Numbers/ })).click();
  await expect(page.getByText("from company")).toBeVisible();
});

function totp(secret: string, ahead: number) {
  const bits = [...secret].map((c) => "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567".indexOf(c).toString(2).padStart(5, "0")).join("");
  const key = Buffer.from(bits.match(/.{8}/g)!.map((b) => parseInt(b, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000) + ahead));
  const digest = createHmac("sha1", key).update(counter).digest();
  const offset = digest[digest.length - 1] & 0x0f;
  return String((digest.readUInt32BE(offset) & 0x7fffffff) % 1_000_000).padStart(6, "0");
}

test("every page in the menu opens, and the public pages link to each other", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "See how it works" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("committee decision");
  await page.getByRole("navigation", { name: "Site" }).getByRole("link", { name: "Security" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Security" })).toBeVisible();

  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Nia");
  await page.getByLabel("Firm name").fill("Menu Capital");
  await page.getByLabel("Work email").fill(`menu${Date.now()}@example.com`);
  await page.getByLabel("Password (10 characters or more)").fill("correct horse battery");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
  for (const name of ["Alerts", "Search", "Diligence", "Committee", "Analytics", "Portfolio", "Tasks", "Overview"]) {
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name, exact: true }).click();
    await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
    await expect(page.locator("main [role=alert]")).toHaveCount(0);
  }
});

test("tabs survive a reload, fields explain themselves, and a wrong address has a way back", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Work email").fill("not-an-email");
  await page.getByLabel("Work email").blur();
  await expect(page.getByRole("alert").filter({ hasText: "@" })).toBeVisible();
  await page.getByLabel("Work email").focus();
  await expect(page.getByRole("alert").filter({ hasText: "@" })).toBeHidden();
  await page.goto("/no-such-page");
  await expect(page.getByRole("heading", { name: "This page does not exist" })).toBeVisible();
});

test("one refused file does not stop the other uploads, and pages cannot be framed", async ({ page }) => {
  const response = await page.goto("/signup");
  expect(response?.headers()["content-security-policy"]).toContain("frame-ancestors 'none'");
  expect(response?.headers()["x-frame-options"]).toBe("DENY");

  await page.getByLabel("Your name").fill("Bo Partner");
  await page.getByLabel("Firm name").fill("Bo Capital");
  await page.getByLabel("Work email").fill(`bo-${Date.now()}@example.com`);
  await page.getByLabel("Password (10 characters or more)").fill("correct horse battery");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Companies" }).click();
  await page.getByLabel("Name", { exact: true }).fill("Acme");
  await page.getByRole("button", { name: "Add company" }).click();
  await page.getByRole("link", { name: /Acme/ }).click();
  await page.getByRole("tab", { name: "Data room" }).click();

  const text = (name: string, mimeType: string) => ({ name, mimeType, buffer: Buffer.from(`Words in ${name}`) });
  await page.getByLabel("Upload PDF, Word, Excel, CSV or text").setInputFiles([text("fake.pdf", "application/pdf"), text("notes.txt", "text/plain")]);
  await expect(page.locator("main [role=alert]")).toContainText("fake.pdf: That file is not a PDF");
  await expect(page.getByRole("link", { name: "notes.txt" })).toBeVisible();
});

test("the owner changes a teammate's role", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Cy Owner");
  await page.getByLabel("Firm name").fill("Cy Capital");
  await page.getByLabel("Work email").fill(`cy-${Date.now()}@example.com`);
  await page.getByLabel("Password (10 characters or more)").fill("correct horse battery");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Settings" }).click();
  await page.getByLabel("Name", { exact: true }).fill("Dee Analyst");
  await page.getByLabel("Email", { exact: true }).fill(`dee-${Date.now()}@example.com`);
  await page.getByRole("button", { name: "Add member" }).click();

  const role = page.getByLabel("Role of Dee Analyst");
  await expect(role).toHaveValue("member");
  await role.selectOption("viewer");
  await expect(role).toBeEnabled();
  await page.reload();
  await expect(role).toHaveValue("viewer");
});
