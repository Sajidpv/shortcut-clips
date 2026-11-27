import { test } from "@playwright/test";

const VPS = [{ width: 1440, height: 900, name: "desktop" }, { width: 390, height: 844, name: "phone" }];
for (const vp of VPS) {
  test(`settings screenshots ${vp.name}`, async ({ page }) => {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    for (const id of ["claude_api", "ollama", "gemini"]) {
      await page.goto(`/settings?provider=${id}`);
      await page.waitForTimeout(1200);
      await page.screenshot({ path: `e2e/screens/responsive/settings-${id}-${vp.name}.png`, fullPage: true });
    }
  });
}
