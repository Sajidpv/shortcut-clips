import { expect, test } from "@playwright/test";

const SHOTS = "e2e/screens";
const ok = (page: import("@playwright/test").Page) => page.locator("[data-confirm]").click();

test("core flow in mock mode", async ({ page }) => {
  // S01 validation
  await page.goto("/");
  await page.getByRole("button", { name: "Get clips" }).click();
  await expect(page.getByRole("alert").first()).toContainText("Paste a YouTube link");
  await page.getByLabel("YouTube link").fill("https://example.com/video");
  await page.getByRole("button", { name: "Get clips" }).click();
  await expect(page.getByRole("alert").first()).toContainText("does not look like");
  await expect(page.getByTestId("project-grid")).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/S01-home.png` });

  // start project -> processing -> suggestions
  await page.getByLabel("YouTube link").fill("https://youtu.be/dQw4w9WgXcQ");
  await page.getByRole("button", { name: "Get clips" }).click();
  await expect(page).toHaveURL(/\/projects\//);
  await expect(page.getByText("Finding best moments")).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/S02-processing.png` });
  await expect(page.getByTestId("clip-card").first()).toBeVisible({ timeout: 20_000 });
  await expect(page.getByTestId("clip-card")).toHaveCount(6);
  await page.screenshot({ path: `${SHOTS}/S03-suggestions.png` });

  // multi-select shows action bar
  await page.getByRole("checkbox", { name: /Select/ }).first().click();
  await expect(page.getByRole("button", { name: /Export 1 clip/ })).toBeVisible();
  await page.getByRole("checkbox", { name: /Select/ }).first().click();

  // open editor
  await page.getByRole("link", { name: /^Edit / }).first().click();
  await expect(page).toHaveURL(/\/clips\//);
  await expect(page.getByTestId("preview-frame")).toBeVisible();
  await expect(page.getByTestId("caption-layer")).toBeVisible();

  // change template
  const cap = page.getByTestId("caption-layer");
  const before = await cap.evaluate((el) => getComputedStyle(el.firstElementChild!).fontFamily);
  await page.getByTestId("template-neon").click();
  await ok(page);
  await expect.poll(() => cap.evaluate((el) => getComputedStyle(el.firstElementChild!).fontFamily)).not.toBe(before);
  await expect(page.getByTestId("save-status")).toHaveText(/Saved/, { timeout: 5000 });

  // drag caption
  const b0 = await cap.boundingBox();
  await page.mouse.move(b0!.x + b0!.width / 2, b0!.y + b0!.height / 2);
  await page.mouse.down();
  await page.mouse.move(b0!.x + b0!.width / 2, b0!.y + b0!.height / 2 - 120, { steps: 8 });
  await page.mouse.up();
  const b1 = await page.getByTestId("caption-layer").boundingBox();
  expect(b1!.y).toBeLessThan(b0!.y - 60);

  // add text layer
  await page.getByTestId("tab-text").click();
  await page.getByTestId("add-text").click();
  await expect(page.getByLabel("Text content")).toBeVisible();
  await page.getByLabel("Text content").fill("PART 1");
  await expect(page.locator('[data-testid^="text-layer-"]')).toContainText("PART 1");

  // other panels render
  for (const t of ["brand", "music", "stickers", "layout", "effects", "audio", "trim"]) {
    await page.getByTestId(`tab-${t}`).click();
    await expect(page.getByTestId("panel")).not.toBeEmpty();
  }
  await page.getByTestId("tab-captions").click();
  await page.screenshot({ path: `${SHOTS}/S04-editor.png` });

  // split at playhead
  await page.getByTestId("tab-trim").click();
  await expect(page.getByTestId("split")).toBeDisabled();
  await page.getByLabel("Scrub").fill(String(await page.getByTestId("trim-start").inputValue().then((v) => +v + 8)));
  await expect(page.getByTestId("split")).toBeEnabled();
  await page.getByTestId("split").click();
  await ok(page);
  await expect(page.getByText("Clip split at playhead")).toBeVisible();
  await expect(page.getByRole("link", { name: "Open part 2" })).toBeVisible();
  await page.getByTestId("tab-layout").click();
  await page.getByRole("button", { name: /Split/ }).click();
  await expect(page.getByTestId("source-video")).toHaveCount(0); // mock has no video; overlays only

  // SEO tab: pick a title, regenerate, copy all
  await page.getByTestId("tab-seo").click();
  await expect(page.getByTestId("seo-title-0")).toBeVisible();
  await expect(page.getByTestId("Hashtags-count")).toHaveText("10/10");
  await expect(page.getByTestId("Keywords-count")).toHaveText("10/10");
  await page.getByTestId("seo-title-2").click();
  await expect(page.getByTestId("seo-title-2")).toHaveAttribute("aria-checked", "true");
  await expect(page.getByLabel("Clip title")).toHaveValue(/doubled revenue/);
  await page.getByLabel("Tone").selectOption("hype");
  await page.getByTestId("seo-regen").click();
  await ok(page);
  await expect(page.getByText("SEO pack regenerated")).toBeVisible();
  await page.getByTestId("seo-title-1").click();
  await page.waitForTimeout(500);
  await page.screenshot({ path: `${SHOTS}/S04-seo.png` });
  await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.getByTestId("copy-all").click();
  await expect(page.getByText("Copied copy all")).toBeVisible();
  const clip = await page.evaluate(() => navigator.clipboard.readText());
  expect(clip).toContain("Nobody tells you this");
  expect(clip).toContain("#shorts");

  // export -> exports page
  await page.getByTestId("export").click();
  await page.getByLabel("Don't ask again").check();
  await ok(page);
  await expect(page.getByText("Export started")).toBeVisible();
  await page.goto("/exports");
  await expect(page.getByTestId("render-row").first()).toBeVisible();
  await expect(page.getByTestId("render-row").first()).toHaveAttribute("data-status", "done", { timeout: 15_000 });
  await expect(page.getByTestId("export-seo").first()).toContainText("Nobody tells you this");
  await expect(page.getByRole("button", { name: /Download .txt/ }).first()).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/S05-exports.png` });
});

test("other routes render", async ({ page }) => {
  for (const [path, text] of [["/settings", "Settings"], ["/brand", "Brand kits"], ["/library", "Library"], ["/projects", "Projects"]] as const) {
    await page.goto(path);
    await expect(page.getByRole("heading", { name: text, exact: true }).first()).toBeVisible();
  }
  await page.goto("/settings");
  await page.screenshot({ path: `${SHOTS}/S06-settings.png` });
});

test("provider failure offers Retry with Basic", async ({ page }) => {
  await page.goto("/projects/p_err");
  await expect(page.getByRole("alert").filter({ hasText: "Something went wrong" })).toContainText("ollama pull");
  await expect(page.getByText("reuses the downloaded video")).toBeVisible();
  await expect(page.getByTestId("retry-basic")).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/S02-error.png` });
  await page.getByTestId("retry-basic").click();
  await ok(page);
  await expect(page.getByTestId("clip-card").first()).toBeVisible({ timeout: 20_000 });
  await page.goto("/");
  await expect(page.getByText("Ollama model not downloaded").first()).toBeVisible();
  await expect(page.getByText("ollama pull").first()).toBeVisible();
});

test("setup: download Ollama model then start is enabled", async ({ page }) => {
  await page.goto("/setup");
  await expect(page.getByTestId("setup-list")).toBeVisible();
  await expect(page.getByTestId("setup-ollama")).toHaveAttribute("data-status", "model_missing");
  await expect(page.getByTestId("setup-whisper")).toHaveAttribute("data-status", "missing");
  await expect(page.getByTestId("setup-ytdlp")).toHaveAttribute("data-status", "outdated");
  await page.getByTestId("setup-whisper").getByTestId("act-whisper").click();
  await expect(page.getByTestId("setup-whisper")).toHaveAttribute("data-status", "downloading");
  await page.getByTestId("pull-qwen2.5:7b").click();
  await expect(page.getByTestId("task-bar").first()).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/S09-setup.png` });
  await expect(page.getByTestId("installed-qwen2.5:7b")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("setup-ollama")).toHaveAttribute("data-status", "ok");
  await page.goto("/");
  await page.getByRole("radio", { name: /Local \(Ollama\)/ }).click();
  await expect(page.getByTestId("get-clips")).toBeEnabled();
});

test("processing progress is smooth and monotonic", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("YouTube link").fill("https://youtu.be/dQw4w9WgXcQ");
  await page.getByRole("button", { name: "Get clips" }).click();
  await expect(page).toHaveURL(/\/projects\//);
  const bar = page.getByRole("progressbar").first();
  await expect(bar).toBeVisible();
  const seen: number[] = [];
  for (let i = 0; i < 20; i++) { seen.push(+((await bar.getAttribute("aria-valuenow")) ?? 0)); await page.waitForTimeout(250); }
  expect(new Set(seen).size).toBeGreaterThanOrEqual(3);
  for (let i = 1; i < seen.length; i++) expect(seen[i]).toBeGreaterThanOrEqual(seen[i - 1]);
  await expect(page.getByTestId("elapsed")).toContainText("elapsed");
  await expect(page.getByTestId("parallel-tasks")).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/S02-progress.png` });
});

test("exports: delete with confirm, cancel keeps it", async ({ page }) => {
  await page.goto("/exports");
  await expect(page.getByTestId("render-row")).toHaveCount(2);
  await page.getByTestId("delete-render").first().click();
  await expect(page.getByRole("alertdialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("alertdialog")).toHaveCount(0);
  await expect(page.getByTestId("render-row")).toHaveCount(2);
  await page.getByTestId("delete-render").first().click();
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByTestId("render-row")).toHaveCount(2);
  await page.getByTestId("delete-render").first().click();
  await ok(page);
  await expect(page.getByTestId("render-row")).toHaveCount(1);
  await page.getByTestId("select-all").click();
  await page.getByTestId("bulk-delete").click();
  await ok(page);
  await expect(page.getByTestId("render-row")).toHaveCount(0);
});

test("editor: ] and [ switch clips", async ({ page }) => {
  await page.goto("/clips/c1");
  await expect(page.getByTestId("preview-frame")).toBeVisible();
  await expect(page.getByTestId("clip-switcher")).toBeVisible();
  const t1 = await page.getByLabel("Clip title").inputValue();
  await page.keyboard.press("]");
  await expect(page).toHaveURL(/\/clips\/c2/);
  await expect(page.getByLabel("Clip title")).not.toHaveValue(t1);
  await expect(page.getByTestId("clip-switcher")).toBeVisible();
  await page.keyboard.press("[");
  await expect(page).toHaveURL(/\/clips\/c1/);
  await page.getByTestId("clip-picker").click();
  await expect(page.getByRole("listbox")).toBeVisible();
});

test("providers: cards render with states", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("provider-cards")).toBeVisible();
  for (const id of ["basic", "ollama", "claude_code", "claude_api", "openai", "gemini"]) await expect(page.getByTestId(`provider-${id}`)).toBeVisible();
  await expect(page.getByTestId("provider-openai")).toHaveAttribute("data-state", "missing");
});
