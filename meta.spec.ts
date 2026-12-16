import { test, expect } from "@playwright/test";

test("Meta compartido y borrador activo", async ({ page: p }) => {
  p.setDefaultTimeout(6000);
  const requests: string[] = [],
    errors: string[] = [];
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("request", (r) => {
    if (r.url().includes("/api/competitive/")) requests.push(r.url());
  });
  const tab = (name: string) =>
    p.getByRole("button", { name, exact: true }).click();
  const grid = p.locator(".tile:enabled");
  const info = p.locator(".inspect");
  const meta = p.locator("tbody tr");
  const league = p.getByLabel("Liga", { exact: true });
  const side = p.getByLabel("Lado histórico");
  const role = p.getByLabel("Posición histórica");
  const label = p.locator(".notice").first();
  const start = Date.now();
  await p.goto("/");
  await expect(label).toContainText("19 partidas");
  console.log("Navigation to statistics ready", Date.now() - start);
  await p.getByLabel("Orden del catálogo").selectOption("presence");
  await expect(grid.first()).toContainText("Nocturne");
  const num = requests.length;
  const t0 = Date.now();
  await grid.first().hover();
  await expect(p.locator(".preview")).toContainText("Nocturne");
  console.log("Hover to preview", Date.now() - t0);
  await info.first().click();
  await expect(p.locator("dialog[open] .profile")).toBeVisible();
  await p.keyboard.press("Escape");
  await expect(p.locator("dialog[open]")).toHaveCount(0);
  await expect(p.locator("footer img")).toHaveCount(0);
  expect(requests.length).toBe(num);
  for (const sort of ["pick_rate", "ban_rate", "name"])
    await p.getByLabel("Orden del catálogo").selectOption(sort);
  for (const check of await p.locator("nav input").all()) {
    if (await check.isChecked()) {
      await check.click();
      await expect(check).not.toBeChecked();
    }
  }
  await info.first().click();
  await tab("Cerrar ×");
  await expect(p.locator("footer img")).toHaveCount(0);
  await p.getByLabel("Orden del catálogo").selectOption("presence");
  for (let i = 1; i <= 8; i++) {
    await grid.first().click();
    await expect(p.locator("footer img")).toHaveCount(i);
  }
  await p.locator(".inspect").first().click();
  await tab("Cerrar ×");
  await expect(p.locator("footer img")).toHaveCount(8);

  await p.locator("nav input").first().click();
  await expect(p.locator("nav input").first()).toBeChecked();
  await p.getByLabel("Liga", { exact: true }).selectOption("HLL");
  await expect(label).toContainText("19 partidas");
  await grid.first().click();
  await expect(p.locator(".primary")).toContainText("Confirmar");
  const time = Date.now();
  await tab("Meta");
  await expect(meta).toHaveCount(173);
  console.log("Meta tab to 173 rows", Date.now() - time);
  await expect(league).toHaveValue("HLL");
  await expect(meta.first()).toContainText("Nocturne");
  await p.locator("th").first().getByRole("button").click();
  await expect(meta.first()).toContainText("Aatrox");
  await p.locator("th").nth(5).getByRole("button").click();
  await expect(meta.first()).toContainText("Nocturne");
  await p.getByPlaceholder("Buscar en el meta").fill("vi");
  await p.getByRole("button", { name: /^Vi · Picks/ }).click();
  await expect(p.locator(".profile")).toContainText("57,9");
  await p.getByPlaceholder("Buscar en el meta").fill("");
  await expect(p.locator(".profile")).toContainText("60,0");
  for (const [width, height] of [
    [1920, 1080],
    [1600, 900],
    [1366, 768],
    [1280, 720],
  ]) {
    await p.setViewportSize({ width, height });
    await expect(p.locator("tbody")).toBeVisible();
    const size = await p.evaluate(() => [
      document.body.scrollWidth,
      document.body.scrollHeight,
      document.querySelector(".tableScroll")!.scrollWidth -
        document.querySelector(".tableScroll")!.clientWidth,
    ]);
    console.log("meta dimensions", size);
    expect(size).toEqual([width, height, 0]);
    await p.screenshot({ path: "test-results/meta-" + width + ".png" });
  }
  await tab("Simulador");
  await expect(p.locator("footer img")).toHaveCount(8);
  await expect(p.locator(".primary")).toContainText("Confirmar");
  for (const [width, height] of [
    [1920, 1080],
    [1600, 900],
    [1366, 768],
    [1280, 720],
  ]) {
    await p.setViewportSize({ width, height });
    await grid.first().hover();
    await expect(p.locator(".preview")).toContainText("WR");
    expect(
      await p.evaluate(() => [
        document.body.scrollWidth,
        document.body.scrollHeight,
      ]),
    ).toEqual([width, height]);
    await p.screenshot({ path: "test-results/simulator-" + width + ".png" });
  }
  await side.selectOption("Red");
  await expect(label).toContainText("19 partidas");
  await tab("Meta");
  await expect(side).toHaveValue("Red");
  await role.selectOption("JG");
  await expect(p.locator(".tableTop")).toContainText("sin filtro de posición");
  await league.selectOption("LCK");
  await expect(label).toContainText("Sin partidas");
  await tab("Restablecer filtros");
  await expect(label).toContainText("19 partidas");
  await p.locator("summary").click();
  await p.locator(".patchMenu label").first().click();
  await p.locator(".patchMenu label").nth(1).click();
  await p.keyboard.press("Escape");
  await expect(label).toContainText("51 partidas");
  await p.getByLabel("Parche objetivo").fill("16.24");
  await tab("Guardar");
  await expect(label).toContainText("Sin partidas");
  await tab("Restablecer filtros");
  await expect(label).toContainText("19 partidas");
  p.on("dialog", (d) => d.accept());
  const upload = p.locator("input[type=file]");
  await upload.setInputFiles({
    name: "2026_test.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("wrong"),
  });
  await expect(p.getByRole("status")).toContainText("incompatible");
  const referenceCSV = process.env.DRAFTIQ_OE_REFERENCE_CSV;
  if (referenceCSV) {
    await upload.setInputFiles(referenceCSV);
    await expect(p.getByRole("status")).toContainText("sin cambios", {
      timeout: 15000,
    });
  }
  await p.route("**/api/competitive/meta?*", async (route) => {
    if (route.request().url().includes("league=LCK"))
      await new Promise((r) => setTimeout(r, 450));
    await route.continue();
  });
  await league.selectOption("LCK");
  await p.waitForTimeout(90);
  await league.selectOption("HLL");
  await expect(label).toContainText("19 partidas");
  await p.waitForTimeout(600);
  await expect(label).toContainText("19 partidas");
  await p.route("**/api/competitive/**", (r) =>
    r.fulfill({ status: 503, json: { detail: "offline" } }),
  );
  await p.reload();
  await expect(p.getByText(/Datos no disponibles/)).toBeVisible();
  await expect(p.locator("footer img")).toHaveCount(8);
  await tab("↶ Deshacer · Ctrl Z");
  await expect(p.locator("footer img")).toHaveCount(7);
  expect(errors).toEqual([]);
});
