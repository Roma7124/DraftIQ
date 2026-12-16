import { expect, test } from "@playwright/test";

test("consulta desde el tablero, ventanas independientes y cuatro anchos", async ({
  page,
}) => {
  const set = await page.request.put("/api/competitive/target-patch", {
    headers: { "X-DraftIQ": "local" },
    data: { patch: "16.20" },
  });
  expect(set.ok()).toBeTruthy();
  await page.goto("/");
  const board = page.locator("article .champions");
  await expect(board).toBeVisible();
  const before = await page.request.get("/api/state").then((r) => r.json());
  await page
    .getByRole("button", { name: "Evidencia de Ahri", exact: true })
    .click();
  const panel = page.getByRole("region", { name: "Evidencia del campeón" });
  await expect(panel).toContainText("Ahri · Consulta sin seleccionar");
  const select = panel.getByLabel("Ventana de relaciones");
  for (const window of ["3patch", "5patch", "90d", "180d", "target"]) {
    const response = page.waitForResponse(
      (r) =>
        r.url().includes("draft-context") &&
        r.url().includes("window=" + window),
    );
    await select.selectOption(window);
    expect((await response).status()).toBe(200);
  }
  await expect(panel).toContainText("Oracle");
  await expect(panel).toContainText("Denegación por posición");
  await panel.getByLabel("Orden descriptivo").selectOption("delta_a");
  for (const width of [1920, 1600, 1366, 1280]) {
    await page.setViewportSize({ width, height: 720 });
    await expect(board).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    await expect(
      panel.getByRole("button", { name: "Cerrar evidencia" }),
    ).toBeInViewport();
  }
  expect(await page.request.get("/api/state").then((r) => r.json())).toEqual(
    before,
  );
  await panel.getByRole("button", { name: "Cerrar evidencia" }).click();
  await expect(panel).toHaveCount(0);
});
