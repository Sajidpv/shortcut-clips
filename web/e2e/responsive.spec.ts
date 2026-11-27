import { expect, test } from "@playwright/test";

const ROUTES: [string, string][] = [["/", "home"], ["/projects", "projects"], ["/projects/p_demo", "suggestions"], ["/clips/c1", "editor"], ["/exports", "exports"], ["/setup", "setup"], ["/settings", "settings"], ["/brand", "brand"], ["/library", "library"]];
const VIEWPORTS = [{ width: 390, height: 844, name: "phone" }, { width: 768, height: 1024, name: "tablet" }, { width: 1440, height: 900, name: "desktop" }];

for (const vp of VIEWPORTS) {
  test(`responsive ${vp.name}: no horizontal scroll, screenshots`, async ({ page }) => {
    test.setTimeout(120_000);
    await page.setViewportSize({ width: vp.width, height: vp.height });
    for (const [path, name] of ROUTES) {
      await page.goto(path);
      await page.waitForTimeout(1500);
      await page.screenshot({ path: `e2e/screens/responsive/${name}-${vp.name}.png` });
      const over = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: innerWidth, bw: document.body.scrollWidth }));
      expect(over.sw, `${path} documentElement scrollWidth at ${vp.name}`).toBeLessThanOrEqual(over.iw);
      expect(over.bw, `${path} body scrollWidth at ${vp.name}`).toBeLessThanOrEqual(over.iw);
    }
  });
}

test("phone: hamburger opens the drawer", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByTestId("hamburger").click();
  await expect(page.getByRole("link", { name: "Exports" })).toBeVisible();
  await page.screenshot({ path: "e2e/screens/responsive/drawer-phone.png" });
});
