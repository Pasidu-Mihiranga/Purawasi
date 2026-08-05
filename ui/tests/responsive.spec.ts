import { expect, test, type Page } from "@playwright/test";

/**
 * Layout regressions, asserted at real viewport widths.
 *
 * Everything checked here passed `tsc` and `vite build` while being broken on a
 * phone, which is exactly why this file exists.
 */

const MIN_TOUCH_TARGET = 40; // px; 44 is the guideline, 40 the enforced floor

async function isMobile(page: Page) {
  return (page.viewportSize()?.width ?? 0) < 768;
}

test.beforeEach(async ({ page }) => {
  // No backend in this harness: fail API calls fast so the shell still renders
  // rather than hanging on pending fetches.
  await page.route("**/api/**", (route) => route.abort());
  await page.goto("/");
  await page.waitForLoadState("domcontentloaded");
});

test("page never scrolls horizontally", async ({ page }) => {
  const overflow = await page.evaluate(() => {
    const el = document.documentElement;
    return el.scrollWidth - el.clientWidth;
  });
  // Allow a sub-pixel rounding tolerance only.
  expect(overflow).toBeLessThanOrEqual(1);
});

test("no element spills past the viewport edge", async ({ page }) => {
  const offenders = await page.evaluate(() => {
    const width = document.documentElement.clientWidth;
    const bad: string[] = [];
    document.querySelectorAll<HTMLElement>("body *").forEach((el) => {
      const rect = el.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) return;
      const style = getComputedStyle(el);
      if (style.position === "fixed" || style.overflowX === "auto") return;
      if (rect.right > width + 1) {
        bad.push(`${el.tagName.toLowerCase()}.${el.className?.toString().slice(0, 60)}`);
      }
    });
    return bad.slice(0, 5);
  });
  expect(offenders).toEqual([]);
});

test("interactive controls meet the touch-target floor", async ({ page }) => {
  const tooSmall = await page.evaluate((min) => {
    const bad: string[] = [];
    document.querySelectorAll<HTMLElement>("button, a[href], input, select").forEach((el) => {
      const rect = el.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) return; // hidden
      if (rect.height < min) {
        bad.push(`${el.tagName.toLowerCase()} "${(el.textContent || "").trim().slice(0, 24)}" h=${Math.round(rect.height)}`);
      }
    });
    return bad.slice(0, 8);
  }, MIN_TOUCH_TARGET);
  expect(tooSmall).toEqual([]);
});

test("every surface is reachable from chat", async ({ page }) => {
  // The bug this replaces: on mobile there was no path from Chat to Services
  // or Documents, because the only switcher rendered inside the non-chat branch.
  const mobile = await isMobile(page);
  const nav = mobile
    ? page.getByRole("navigation", { name: "Main navigation" })
    : page.locator("header");

  await expect(nav).toBeVisible();
  for (const label of ["My Services", "Documents"]) {
    await expect(nav.getByRole("button", { name: new RegExp(label, "i") })).toBeVisible();
  }
});

test("bottom navigation is mobile-only", async ({ page }) => {
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  if (await isMobile(page)) {
    await expect(nav).toBeVisible();
  } else {
    await expect(nav).toBeHidden();
  }
});

test("switching to My Services renders its heading", async ({ page }) => {
  const mobile = await isMobile(page);
  const scope = mobile
    ? page.getByRole("navigation", { name: "Main navigation" })
    : page.locator("header");

  await scope.getByRole("button", { name: /My Services/i }).click();

  await expect(page.getByRole("heading", { name: "My Services" })).toBeVisible();
});

test("the low-bandwidth toggle is reachable on every width", async ({ page }) => {
  // Previously hidden below `sm`, i.e. hidden from the users who need it most.
  await expect(page.getByRole("button", { name: /Low-data|^Data$/ })).toBeVisible();
});

test("the desktop sidebar appears only above the mobile breakpoint", async ({ page }) => {
  const sidebar = page.locator("aside").first();
  if (await isMobile(page)) {
    await expect(sidebar).toBeHidden();
  } else {
    await expect(sidebar).toBeVisible();
  }
});

test("wide content scrolls inside its own container", async ({ page }) => {
  const bad = await page.evaluate(() => {
    const offenders: string[] = [];
    document.querySelectorAll<HTMLElement>("table").forEach((table) => {
      const parent = table.parentElement;
      const scrolls = parent && getComputedStyle(parent).overflowX !== "visible";
      if (!scrolls) offenders.push("table without an overflow-x wrapper");
    });
    return offenders;
  });
  expect(bad).toEqual([]);
});
