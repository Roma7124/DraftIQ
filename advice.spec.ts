import { test, expect } from "@playwright/test";
test("alternativas informativas por turno y comparación", async ({
  page: p,
}) => {
  p.setDefaultTimeout(5500);
  const errors: string[] = [];
  p.on("pageerror", (e) => errors.push(e.message));
  const click = (name: string) =>
    p.getByRole("button", { name, exact: true }).click();
  const choices = p.locator(".advice .alt");
  const modal = p.locator(".adviceDialog");
  const mode = p.getByLabel("Modo de alternativas");
  const count = p.locator("footer img");
  const start = Date.now();
  await p.goto("/");
  await expect(choices.first()).toBeVisible();
  console.log("navigation to alternatives ms", Date.now() - start);
  await choices.first().click();
  await expect(modal).toContainText("Referencia de meta");
  await expect(modal).toContainText("bloqueo");
  await p.keyboard.press("Escape");
  await expect(count).toHaveCount(0);
  await mode.selectOption("tournament");
  await expect(p.locator(".advice")).toContainText(
    /Revisa|Sin alternativas|Bans/,
  );
  await mode.selectOption("meta");
  await click("Meta");
  await click("Simulador");
  await expect(mode).toHaveValue("meta");
  for (const check of await p.locator("nav input").all())
    if (await check.isChecked()) await check.click();
  for (let i = 1; i <= 7; i++) {
    await p.locator(".tile:enabled").first().click();
    await expect(count).toHaveCount(i);
  }
  await expect(choices.first()).toBeVisible();
  await choices.first().click();
  await expect(modal).toContainText("Pick consecutivo");
  await expect(modal).toContainText("A favor");
  await expect(modal).toContainText("En contra");
  for (const [width, height] of [
    [1280, 720],
    [1366, 768],
    [1600, 900],
    [1920, 1080],
  ]) {
    await p.setViewportSize({ width, height });
    expect(
      await modal.evaluate((d) => d.scrollWidth <= d.clientWidth + 1),
    ).toBeTruthy();
  }
  await p.keyboard.press("Escape");
  await expect(count).toHaveCount(7);
  await p.keyboard.press("Control+z");
  await expect(count).toHaveCount(6);
  await expect(choices.first()).toBeVisible();
  await p.route("**/api/recommendations", (r) =>
    r.fulfill({ status: 503, json: {} }),
  );
  await mode.selectOption("personal");
  await expect(p.locator(".advice")).toContainText(
    "Alternativas no disponibles",
  );
  await p.locator(".tile:enabled").first().click();
  await expect(count).toHaveCount(7);
  p.once("dialog", (d) => d.accept());
  await click("Reiniciar");
  await expect(count).toHaveCount(0);
  for (const check of await p.locator("nav input").all())
    if (!(await check.isChecked())) await check.click();
  expect(errors).toEqual([]);
});
