import { expect, test } from "@playwright/test";

const adminEmail = process.env.PLAYWRIGHT_ADMIN_EMAIL;
const adminPassword = process.env.PLAYWRIGHT_ADMIN_PASSWORD;

test("superusers can review operations, manage accounts, and inspect audited activity", async ({ page, request }) => {
  test.skip(!adminEmail || !adminPassword, "Provide PLAYWRIGHT_ADMIN_EMAIL and PLAYWRIGHT_ADMIN_PASSWORD for the admin flow.");
  test.setTimeout(90_000);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/dash", { waitUntil: "networkidle" });
  await page.getByLabel("Email address").fill(adminEmail!);
  await page.getByLabel("Password").fill(adminPassword!);
  await page.getByRole("button", { name: "Sign in to operations" }).click();
  await expect(page.getByRole("heading", { name: "Download activity" })).toBeVisible();
  await expect(page.getByText("Latch operations", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Understand usage, protect accounts, and keep downloads moving.", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Refresh all data", exact: true })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Stack health" })).toBeVisible();
  await expect(page.getByText("Query succeeded", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "30 days", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Download activity" })).toBeVisible();

  await page.getByRole("tab", { name: "Accounts", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Account management" })).toBeVisible();
  await page.getByLabel("Search email").fill(adminEmail!);
  await page.getByRole("button", { name: "Search", exact: true }).click();
  const row = page.getByRole("row").filter({ hasText: adminEmail! });
  await expect(row).toHaveCount(1);
  await expect(row.getByText("Superuser", { exact: true })).toBeVisible();
  await row.getByRole("button", { name: "Manage", exact: true }).click();
  const details = page.getByRole("dialog");
  await expect(details.getByRole("heading", { name: adminEmail! })).toBeVisible();
  await expect(details.getByRole("heading", { name: "Credit ledger" })).toBeVisible();
  await expect(details.getByRole("heading", { name: "Admin history" })).toBeVisible();
  await details.getByRole("button", { name: "Close account details" }).click();

  await row.getByRole("button", { name: `Adjust credits for ${adminEmail}` }).click();
  await expect(details.getByRole("heading", { name: "Adjust balance." })).toBeVisible();
  await details.getByRole("spinbutton", { name: "Credit adjustment", exact: true }).fill("5");
  await details.getByLabel("Reason").fill("Browser validation");
  await details.getByRole("button", { name: "Save adjustment" }).click();
  await expect(page.getByRole("status")).toHaveText(`Added 5 credits for ${adminEmail}.`);
  await expect(details).not.toBeVisible();

  const targetEmail = `browser-${crypto.randomUUID()}@example.com`;
  const registrationResponse = await request.post("/api/auth/register", {
    data: { email: targetEmail, password: "correct-horse-42" },
  });
  expect(registrationResponse.status()).toBe(201);
  const registration = await registrationResponse.json();
  const verificationResponse = await request.post("/api/auth/verify", {
    data: { token: registration.dev_verification_token },
  });
  expect(verificationResponse.status()).toBe(200);
  await page.getByLabel("Search email").fill("");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await page.getByRole("combobox", { name: "State", exact: true }).selectOption("active");
  await page.getByRole("combobox", { name: "Role", exact: true }).selectOption("user");
  const targetRow = page.getByRole("row").filter({ hasText: targetEmail });
  await expect(targetRow).toBeVisible();
  await targetRow.getByRole("button", { name: "Manage", exact: true }).click();
  await details.getByRole("button", { name: "Suspend", exact: true }).click();
  await details.getByLabel("Reason").fill("Browser safeguard validation");
  await details.getByRole("button", { name: "Suspend account", exact: true }).click();
  await page.getByRole("combobox", { name: "State", exact: true }).selectOption("suspended");
  await page.getByLabel("Search email").fill(targetEmail);
  await page.getByRole("button", { name: "Search", exact: true }).click();
  const suspendedRow = page.getByRole("row").filter({ hasText: targetEmail! });
  await expect(suspendedRow.getByText("Suspended", { exact: true })).toBeVisible();
  await suspendedRow.getByRole("button", { name: "Manage", exact: true }).click();
  await details.getByRole("button", { name: "Reactivate", exact: true }).click();
  await details.getByLabel("Reason").fill("Browser safeguard validation complete");
  await details.getByRole("button", { name: "Reactivate account", exact: true }).click();
  await expect(page.getByRole("status")).toHaveText(`Reactivated ${targetEmail}.`);
  await expect(details).not.toBeVisible();
  await page.getByRole("combobox", { name: "State", exact: true }).selectOption("active");
  const activeRow = page.getByRole("row").filter({ hasText: targetEmail! });
  await expect(activeRow.getByText("Verified", { exact: true })).toBeVisible();

  await page.getByRole("tab", { name: "Audit log" }).click();
  await expect(page.getByRole("heading", { name: "Administrator audit log" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Audit table" }).getByText("Browser validation", { exact: true }).first()).toBeVisible();
  await page.getByRole("tab", { name: "Jobs", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Job triage" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Status", exact: true })).toBeVisible();
  const inspectionResponse = await page.request.post("/api/inspections", {
    data: { url: "https://www.youtube.com/watch?v=aqz-KE-bpKQ" },
  });
  expect(inspectionResponse.status()).toBe(201);
  const inspection = await inspectionResponse.json();
  const jobResponse = await page.request.post("/api/jobs", {
    data: {
      inspection_id: inspection.id,
      mode: "video",
      quality: "full_hd",
      asset_ids: [],
      idempotency_key: `admin-browser-${crypto.randomUUID()}`,
    },
  });
  expect(jobResponse.status()).toBe(201);
  const createdJob = await jobResponse.json();
  await expect.poll(async () => {
    const response = await page.request.get(`/api/jobs/${createdJob.id}`);
    return (await response.json()).status;
  }).toBe("ready");  await page.getByLabel("Search jobs").fill(createdJob.id.slice(0, 8));
  await page.getByRole("button", { name: "Search", exact: true }).click();
  const jobRow = page.locator("#jobs-panel tbody tr");
  await expect(jobRow).toHaveCount(1);
  await expect(jobRow.getByText(`#${createdJob.id.slice(0, 8)}`, { exact: true })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Reserved credits", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /Cancel/ })).toHaveCount(0);
  await jobRow.getByRole("button", { name: "Details", exact: true }).click();
  const jobDetails = page.getByRole("dialog");
  await expect(jobDetails.getByRole("heading", { name: inspection.title })).toBeVisible();
  await expect(jobDetails.getByText("Source URL", { exact: true })).toBeVisible();
  await expect(jobDetails.getByRole("link", { name: inspection.canonical_url })).toHaveAttribute("href", inspection.canonical_url);
  await expect(jobDetails.getByText(createdJob.id, { exact: true })).toBeVisible();
  await expect(jobDetails.getByText("100%", { exact: true })).toBeVisible();
  await expect(jobDetails.getByText(`${createdJob.quote} credits`, { exact: true })).toBeVisible();
  await jobDetails.getByRole("button", { name: "Close job details" }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(jobRow).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)).toBe(false);
  expect(await jobRow.locator(".job-primary strong").evaluate((element) => getComputedStyle(element).overflowWrap)).toBe("anywhere");
  expect(await jobRow.locator(".account-email").evaluate((element) => getComputedStyle(element).whiteSpace)).toBe("normal");
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.reload({ waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { name: "Download activity" })).toBeVisible();

  await page.getByRole("tab", { name: "Accounts", exact: true }).click();
  await page.getByLabel("Search email").fill(adminEmail!);
  await page.getByRole("button", { name: "Search", exact: true }).click();
  const ownRow = page.getByRole("row").filter({ hasText: adminEmail! });
  await ownRow.getByRole("button", { name: "Manage", exact: true }).click();
  await details.getByRole("button", { name: "Revoke sessions", exact: true }).click();
  await details.getByLabel("Reason").fill("Browser self-revocation validation");
  await details.getByRole("button", { name: "Revoke all sessions", exact: true }).click();
  await expect(page.getByRole("button", { name: "Sign in to operations" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Control room." }).getByRole("alert")).toHaveText("Your sessions were revoked. Sign in again.");
  expect(errors).toEqual([]);
});
