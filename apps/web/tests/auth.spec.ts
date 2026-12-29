import { expect, test } from "@playwright/test";

test("ALTCHA signup solves the widget and creates an account", async ({ page }) => {
  test.skip(process.env.CAPTCHA_PROVIDER !== "altcha", "Run with CAPTCHA_PROVIDER=altcha and test ALTCHA keys.");
  await page.goto("/");
  await page.getByRole("button", { name: "Free account" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Email address").fill(`altcha-${crypto.randomUUID()}@example.com`);
  await dialog.getByLabel("Password").fill("correct-horse-42");
  await expect(dialog.locator("altcha-widget")).toBeVisible();
  await expect(dialog.locator('input[name="altcha"]')).toHaveValue(/.+/, { timeout: 30_000 });
  await dialog.getByRole("button", { name: "Create free account" }).click();
  await expect(dialog).not.toBeVisible();
  await expect(page.locator(".account-button")).toBeVisible();
});

test("unverified registrations can request another verification email", async ({ page }) => {
  await page.route("**/api/auth/register", (route) => route.fulfill({
    status: 201,
    json: {
      user: {
        id: "pending-user",
        email: "pending@example.com",
        verified: false,
        is_superuser: false,
        is_suspended: false,
      },
    },
  }));
  let resent = false;
  await page.route("**/api/auth/resend-verification", (route) => {
    resent = true;
    return route.fulfill({ json: { status: "If the account needs verification, a new email has been scheduled." } });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Free account" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Email address").fill("pending@example.com");
  await dialog.getByLabel("Password").fill("correct-horse-42");
  await dialog.getByRole("button", { name: "Create free account" }).click();
  const resend = dialog.getByRole("button", { name: "Resend verification email" });
  await expect(resend).toBeVisible();
  await resend.click();
  await expect(dialog.getByRole("status")).toContainText("new email has been scheduled");
  expect(resent).toBe(true);
});
