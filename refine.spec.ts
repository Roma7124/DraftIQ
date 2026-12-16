import { test, expect } from "@playwright/test";
test("propuestas, bloqueos y análisis final", async ({ page: p }) => {
  p.setDefaultTimeout(6000);
  const click = (name: string) =>
    p.getByRole("button", { name, exact: true }).click();
  const count = p.locator("footer img");
  const errors: string[] = [];
  p.on("pageerror", (e) => errors.push(e.message));
  await p.route("**/api/proposals/**", (r) =>
    r.fulfill({
      json: ["254", "157", "777", "67"].map((id) => ({
        id,
        grade: "A",
        n: 4,
        total: 10,
        wins: 2,
        days: 3,
        active: 6,
        recent: 1,
        start: "2026-12-01",
        last: "2026-12-02",
        interval: [15, 85],
      })),
    }),
  );
  await p.goto("/");
  await expect(p.locator(".tile").first()).toBeVisible();
  if (await count.count()) {
    p.once("dialog", (d) => d.accept());
    await click("Reiniciar");
    await expect(count).toHaveCount(0);
  }
  await click("Equipo y pools");
  await p.locator(".tile").filter({ hasText: "Vayne" }).click();
  await click("Propuestas · TOP");
  await expect(p.locator(".proposal").last()).toContainText("Manual S");
  await p.getByText("Categorías manuales y acceso a Torneo").click();
  const vayne = p.locator(".advRole").filter({ hasText: "Vayne · Manual S" });
  await expect(vayne).toContainText("Pendiente · Sin acceso a Torneo");
  await vayne.getByRole("button", { name: "Confirmar manual" }).click();
  await expect(vayne).toContainText("Confirmada · Torneo");
  await p.getByRole("button", { name: "Aceptar", exact: true }).first().click();
  await p.getByLabel("Categoría provisional 254").selectOption("S");
  await p
    .getByRole("button", { name: "Descartar", exact: true })
    .last()
    .click();
  await click("Aceptar pendientes (1)");
  await p
    .getByRole("button", { name: "Confirmar", exact: true })
    .first()
    .click();
  await expect(p.locator(".proposal").first()).toContainText("Manual S");
  await click("Cerrar");
  await click("Guardar equipo");
  await expect(p.getByText("Equipo y pools", { exact: true })).toBeVisible();
  await p.reload();
  await click("Equipo y pools");
  await click("Propuestas · TOP");
  await expect(p.locator(".proposal").first()).toContainText("Manual S");
  await p.getByText("Categorías manuales y acceso a Torneo").click();
  await expect(vayne).toContainText("Confirmada · Torneo");
  await expect(p.getByLabel("Categoría provisional 157")).toHaveValue("A");
  await expect(p.locator(".proposal").nth(2)).toContainText(
    "Recuperar descartada",
  );
  await p.getByLabel("Jugador de la revisión").selectOption("JG");
  await p.getByLabel("Seleccionar Vi", { exact: true }).check();
  await p.getByLabel("Seleccionar Yasuo", { exact: true }).check();
  await p.getByLabel("Categoría a confirmar 254").selectOption("B");
  await click("Confirmar selección (2)");
  await expect(p.locator(".proposal").first()).toContainText("Manual B");
  await expect(p.locator(".proposal").nth(1)).toContainText("Manual A");
  await click("Cerrar");
  await click("Cancelar");
  await p.getByLabel("Mi lado").selectOption("Azul");
  for (const box of await p.locator("nav input").all())
    if (await box.isChecked()) await box.click();
  for (let i = 1; i <= 20; i++) {
    const tile =
      i === 7
        ? p.locator('.tile[title="Vi"]')
        : p.locator(".tile:enabled").first();
    await tile.click();
    await expect(count).toHaveCount(i);
    if (i === 7) {
      const role = p.getByLabel("Posición Vi", { exact: true });
      await expect(role.locator("option").first()).toContainText("Auto TOP ↔");
      await role.selectOption("MID");
      await expect(role).toHaveValue("MID");
    }
  }
  await expect(p.getByLabel("Posición Vi", { exact: true })).toHaveValue("MID");
  await click("Analizar draft");
  await expect(p.locator(".evidenceRow")).toHaveCount(35);
  for (const [width, height] of [
    [1280, 720],
    [1366, 768],
    [1600, 900],
    [1920, 1080],
  ]) {
    await p.setViewportSize({ width, height });
    expect(
      await p
        .locator(".refine")
        .evaluate((d) => d.scrollWidth <= d.clientWidth + 1),
    ).toBeTruthy();
  }
  await p.screenshot({ path: "test-results/post-draft.png" });
  await click("Cerrar");
  await expect(count).toHaveCount(20);
  p.once("dialog", (d) => d.accept());
  await click("Reiniciar");
  await expect(count).toHaveCount(0);
  expect(errors).toEqual([]);
});
