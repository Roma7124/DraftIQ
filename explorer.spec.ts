import { expect, test } from "@playwright/test";

test("explorador explica exclusiones y permite consultar alternativas", async ({
  page: p,
}) => {
  const errors: string[] = [];
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("dialog", (d) => d.accept());
  await p.goto("/");
  const more = p.getByRole("button", { name: "Ver más alternativas" });
  const why = p.getByRole("button", { name: "¿Por qué no este campeón?" });
  const panel = p.getByRole("dialog", { name: "Explorar candidatos" });
  const actions = p.locator("footer img");
  if (await actions.count()) await p.keyboard.press("Control+z");
  await expect(actions).toHaveCount(0);
  await p.getByLabel("Modo de alternativas").selectOption("meta");
  await more.click();
  await expect(panel).toContainText("Todas las alternativas elegibles");
  await expect(panel.getByText(/campeones · \d+ elegibles/)).toBeVisible();
  await panel.getByLabel("Agrupar candidatos").selectOption("perspective");
  await expect(panel.locator("details")).not.toHaveCount(0);
  await panel.getByRole("button", { name: "Cerrar", exact: true }).click();
  await why.click();
  const find = panel.getByLabel("Buscar candidato");
  await find.fill("Aatrox");
  await panel.getByRole("button", { name: "Aatrox", exact: true }).click();
  await expect(panel).toContainText("Legal en el tablero");
  await expect(panel).toContainText("Oracle’s Elixir");
  await expect(actions).toHaveCount(0);
  await p.setViewportSize({ width: 1280, height: 720 });
  expect(await panel.evaluate((e) => e.scrollWidth <= e.clientWidth + 1)).toBe(
    true,
  );
  await p.screenshot({ path: "test-results/advice-explorer.png" });
  await p.keyboard.press("Escape");
  for (const input of await p.locator("nav input").all()) {
    if (await input.isChecked()) await input.click();
    await expect(input).not.toBeChecked();
  }
  await p.locator('button.tile[title="Aatrox"]').click();
  await expect(actions).toHaveCount(1);
  await why.click();
  await panel.getByLabel("Buscar candidato").fill("Aatrox");
  await panel.getByRole("button", { name: "Aatrox", exact: true }).click();
  await expect(panel).toContainText("Ya baneado");
  await expect(panel).toContainText("No disponible");
  await p.keyboard.press("Escape");
  await p.keyboard.press("Control+z");
  await expect(actions).toHaveCount(0);
  for (const input of await p.locator("nav input").all()) {
    if (!(await input.isChecked())) await input.click();
    await expect(input).toBeChecked();
  }
  expect(errors).toEqual([]);
});
