import { expect, test, type Page } from "@playwright/test";

const ads = {
  provider: "adsense",
  client_id: "ca-pub-test",
  slots: { home: "home-slot", download: "download-slot", processing: "processing-slot", history: "history-slot" },
};

async function enableAds(page: Page) {
  await page.route("**/api/config", (route) => route.fulfill({
    json: { turnstile_site_key: "", captcha_provider: "disabled", ads },
  }));
  await page.route("https://pagead2.googlesyndication.com/**", (route) => route.fulfill({
    contentType: "application/javascript",
    body: "window.adsbygoogle = window.adsbygoogle || [];",
  }));
}

test("configured AdSense units appear at each workflow placement", async ({ page }) => {
  await enableAds(page);
  await page.goto("/");
  await expect(page.locator('[data-ad-placement="home"]')).toBeVisible();
  await expect(page.locator('.hero + [data-ad-placement="home"]')).toBeVisible();
  await expect(page.locator('[data-ad-placement="home"] ins')).toHaveAttribute("data-ad-slot", "home-slot");

  await page.getByLabel("Media link").fill("https://www.youtube.com/watch?v=aqz-KE-bpKQ");
  await page.getByRole("button", { name: "Get media" }).click();
  await expect(page.locator("#result-heading")).toBeVisible();
  await expect(page.locator('.hero + [data-ad-placement="download"]')).toBeVisible();
  await expect(page.locator('[data-ad-placement="download"] ins')).toHaveAttribute("data-ad-slot", "download-slot");
  const inspectionId = await page.evaluate(() => JSON.parse(sessionStorage.getItem("latch-draft") || "{}").id);
  const queuedJob = {
    id: "queued-ad",
    inspection_id: inspectionId,
    title: "Queued download",
    platform: "youtube",
    mode: "video",
    quality: "full_hd",
    quote: 6,
    status: "queued",
    progress: 0.02,
    error_code: null,
    created_at: new Date().toISOString(),
    file: null,
  };
  await page.route("**/api/jobs", (route) => {
    if (route.request().method() === "POST") return route.fulfill({ status: 201, json: queuedJob });
    return route.continue();
  });
  await page.route("**/api/jobs/queued-ad", (route) => route.fulfill({ json: queuedJob }));
  await page.getByRole("button", { name: /Sign up & download/ }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Email address").fill(`ads-${crypto.randomUUID()}@example.com`);
  await dialog.getByLabel("Password").fill("correct-horse-42");
  await dialog.getByRole("button", { name: "Create free account" }).click();
  await expect(page.locator('.hero + [data-ad-placement="processing"]')).toBeVisible();
  await expect(page.locator('[data-ad-placement="processing"] ins')).toHaveAttribute("data-ad-slot", "processing-slot");

  await page.locator(".account-button").click();
  await expect(page.locator(':is(.history-list, .empty-history) + [data-ad-placement="history"]')).toBeVisible();
  await expect(page.locator('[data-ad-placement="history"] ins')).toHaveAttribute("data-ad-slot", "history-slot");
});

test("disabled ads render a local placeholder and no third-party script", async ({ page }) => {
  const adRequests: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("googlesyndication.com")) adRequests.push(request.url());
  });
  await page.goto("/", { waitUntil: "networkidle" });
  await expect(page.locator(".ad-slot")).toHaveCount(1);
  await expect(page.locator(".ad-slot")).toHaveText("Advertise here");
  await expect(page.locator('.hero + [data-ad-placement="home"]')).toBeVisible();
  await expect(page.locator(".adsbygoogle")).toHaveCount(0);
  expect(adRequests).toEqual([]);
});
