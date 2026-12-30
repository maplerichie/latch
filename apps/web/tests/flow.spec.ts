import { expect, test, type Page } from "@playwright/test";

async function inspect(page: Page, url = "https://www.youtube.com/watch?v=aqz-KE-bpKQ") {
  await page.goto("/", { waitUntil: "networkidle" });
  await page.getByLabel("Media link").fill(url);
  await expect(page.getByLabel("Media link")).toHaveValue(url);
  await expect(page.getByRole("button", { name: "Get media" })).toBeEnabled();
  await page.getByRole("button", { name: "Get media" }).click();
  await expect(page.locator("#result-heading")).toBeVisible();
  await expect(page.locator("main")).toHaveClass(/has-media/);
  await expect(page.locator(".hero-copy")).toHaveCount(0);
  await expect(page.locator(".paste-form").getByRole("button", { name: "New link" })).toBeVisible();
}

async function signupAfterChoosing(page: Page) {
  await page.getByRole("button", { name: /Sign up & download/ }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("heading", { name: "Create your account." })).toBeVisible();
  await dialog.getByLabel("Email address").fill(`browser-${crypto.randomUUID()}@example.com`);
  await dialog.getByLabel("Password").fill("correct-horse-42");
  await dialog.getByRole("button", { name: "Create free account" }).click();
  await expect(page.getByRole("heading", { name: "Your file is ready" })).toBeVisible({ timeout: 30_000 });
}

test("home keeps supported platforms and legal navigation within reach", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Latch social media downloader" })).toBeAttached();
  await expect(page.getByLabel("Media link")).toHaveAttribute("placeholder", "Paste a link");
  await expect(page.getByRole("heading", { name: "Support", exact: true })).toBeVisible();
  await expect(page.locator(".support-platform")).toHaveCount(7);
  await expect(page.locator(".support-platform").first().getByRole("listitem")).toHaveCount(3);
  await expect(page.getByText("YouTube", { exact: true })).toBeVisible();
  await expect(page.getByText("TikTok", { exact: true })).toBeVisible();
  await expect(page.getByText("Douyin", { exact: true })).toBeVisible();
  await expect(page.getByText("XiaoHongShu", { exact: true })).toBeVisible();
  await expect(page.getByText("Instagram", { exact: true })).toBeVisible();
  await expect(page.locator(".how-section")).toHaveCount(0);
  await expect(page.locator(".credit-callout")).toHaveCount(0);
  await page.getByRole("link", { name: "Terms", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Terms & fair use" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("discovery metadata and machine-readable routes are crawlable", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator('meta[property="og:title"]')).toHaveAttribute("content", "Latch — Social media downloader");
  await expect(page.locator('meta[name="twitter:card"]')).toHaveAttribute("content", "summary_large_image");
  const canonical = await page.locator('link[rel="canonical"]').getAttribute("href");
  expect(canonical).toBe(new URL("/", page.url()).href.replace(/\/$/, ""));
  const structured = JSON.parse(await page.locator('script[type="application/ld+json"]').textContent() || "{}");
  expect(structured["@graph"].map((item: { "@type": string }) => item["@type"])).toEqual(["WebSite", "WebApplication", "FAQPage"]);

  const robots = await page.request.get("/robots.txt");
  expect(robots.status()).toBe(200);
  expect(await robots.text()).toContain("Disallow: /dash");
  const sitemap = await page.request.get("/sitemap.xml");
  expect(sitemap.status()).toBe(200);
  expect(await sitemap.text()).toContain("/legal/terms");
  const llms = await page.request.get("/llms.txt");
  expect(llms.status()).toBe(200);
  expect(await llms.text()).toContain("# Latch");
  const image = await page.request.get("/opengraph-image");
  expect(image.status()).toBe(200);
  expect(image.headers()["content-type"]).toContain("image/png");
  expect((await image.body()).length).toBeGreaterThan(1000);
  const dashboard = await page.request.get("/dash");
  expect(await dashboard.text()).toMatch(/name="robots" content="noindex, ?nofollow"/);
});
test("highest-quality video preserves selection through signup and downloads", async ({ page }) => {
  await inspect(page);
  await expect(page.getByLabel("Media link")).toHaveValue(/youtube/);
  await page.reload({ waitUntil: "networkidle" });
  await expect(page.locator("#result-heading")).toBeVisible();
  await expect(page.getByLabel("Media link")).toHaveValue(/youtube/);
  await expect(page.getByRole("radio", { name: /Full HD/ })).toBeChecked();
  await expect(page.getByRole("button", { name: "Sign up & download · 6 credits" })).toBeVisible();
  await expect(page.locator(".caption-text")).toContainText("open movie fixture");
  await page.getByRole("button", { name: "Caption & post text" }).click();
  await expect(page.locator(".caption-text")).toBeVisible();
  await page.getByRole("button", { name: "Caption & post text" }).click();
  await expect(page.locator(".caption-text")).toBeHidden();
  await page.getByRole("radio", { name: /Highest quality/ }).check();
  await expect(page.getByText("15 credits", { exact: true }).last()).toBeVisible();
  await signupAfterChoosing(page);
  await expect(page.getByText("available for 60 minutes")).toBeVisible();
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download file" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/\.mp4$/);
  expect(await download.failure()).toBeNull();
  await page.getByRole("button", { name: "Open account panel" }).click();
  await expect(page.getByRole("heading", { name: "Credits & downloads" })).toBeVisible();
  await expect(page.locator(".credit-balance strong")).toHaveText("435");
});

test("playlist selection aggregates quotes and downloads a ZIP", async ({ page }) => {
  await inspect(page, "https://www.youtube.com/playlist?list=PLfixture");
  await expect(page.locator("#result-heading")).toHaveText("Open movie playlist fixture");
  const items = page.locator(".playlist-items input[type=checkbox]");
  await expect(items).toHaveCount(3);
  await expect(items.nth(0)).toBeChecked();
  await expect(items.nth(1)).toBeChecked();
  await expect(items.nth(2)).toBeChecked();
  await page.getByRole("button", { name: "Clear", exact: true }).click();
  await expect(page.getByRole("button", { name: /Sign up & download/ })).toBeDisabled();
  await items.nth(0).check();
  await items.nth(1).check();
  await expect(page.locator(".download-summary")).toContainText("ZIP");
  await expect(page.locator(".download-summary")).toContainText("6 credits");
  await signupAfterChoosing(page);
  await expect(page.locator(".ready-panel strong")).toHaveText(/\.zip$/);
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download file" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/\.zip$/);
  expect(await download.failure()).toBeNull();
});
test("audio mode returns an original-quality audio file", async ({ page }) => {
  await inspect(page, "https://www.tiktok.com/@creator/video/123456");
  await page.getByRole("tab", { name: "Audio" }).click();
  await expect(page.getByText("Highest quality audio", { exact: true })).toBeVisible();
  await signupAfterChoosing(page);
  await expect(page.locator(".ready-panel strong")).toHaveText(/\.m4a$/);
  await page.getByRole("button", { name: "Open account panel" }).click();
  await expect(page.locator(".credit-balance strong")).toHaveText("447");
});

test("image selection and mobile layout stay usable", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await inspect(page, "https://www.instagram.com/p/ABC123/");
  await expect(page.getByRole("tab", { name: /Images/ })).toBeVisible();
  await page.getByRole("button", { name: "Clear all" }).click();
  const checkboxes = page.getByRole("checkbox");
  await checkboxes.nth(0).check();
  await checkboxes.nth(1).check();
  await expect(page.getByRole("button", { name: /Sign up & download · 4 credits/ })).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
  expect(overflow).toBe(false);
  await signupAfterChoosing(page);
  await expect(page.getByRole("button", { name: "Open account panel" })).toBeVisible();
  await expect(page.locator(".ready-panel strong")).toHaveText(/\.zip$/);
  await expect(page.getByText("available for 60 minutes")).toBeVisible();
});

test("text-only posts allow free selection and copy the complete caption", async ({ page }) => {
  await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
  const content = "The first line is selectable.\n\nThe second paragraph stays intact and can be copied in one click.";
  await inspect(page, "https://x.com/creator/status/text-only");
  await expect(page.locator("#result-heading")).toBeVisible();
  const caption = page.locator(".caption-text");
  expect(await caption.textContent()).toBe(content);
  await caption.selectText();
  await expect(page.getByRole("button", { name: /Sign up & download/ })).toHaveCount(0);
  await page.getByRole("button", { name: "Copy all" }).click();
  await expect(page.getByRole("button", { name: "Copied" })).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(content);
});

test("saved selections from before captions remain readable", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await inspect(page);
  await page.evaluate(() => {
    const draft = JSON.parse(sessionStorage.getItem("latch-draft") || "{}");
    delete draft.caption;
    sessionStorage.setItem("latch-draft", JSON.stringify(draft));
  });
  await page.reload({ waitUntil: "networkidle" });
  await expect(page.locator("#result-heading")).toBeVisible();
  await expect(page.getByRole("radio", { name: /Full HD/ })).toBeChecked();
  expect(errors).toEqual([]);
});

test("Douyin and XiaoHongShu links inspect through the same workflow", async ({ page }) => {
  for (const [url, platform] of [
    ["https://www.douyin.com/video/7312345678901234567", "Douyin"],
    ["https://www.xiaohongshu.com/explore/6411cf99000000001300b6d9", "XiaoHongShu"],
  ]) {
    await inspect(page, url);
    await expect(page.locator(".platform-badge")).toHaveText(platform);
    await expect(page.locator(".caption-text")).toContainText("open movie fixture");
    await expect(page.getByRole("radio", { name: /Full HD/ })).toBeChecked();
  }
});
