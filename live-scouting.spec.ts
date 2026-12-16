import { expect, test } from "@playwright/test";
test("plantillas LAS, resolución offline y reanudación", async ({
  page: p,
}) => {
  await p.goto("/");
  await p.getByRole("button", { name: "Scouting", exact: true }).click();
  const dialog = p.locator("dialog.scout[open]");
  await dialog
    .getByRole("button", { name: "Actualización Riot y plantillas" })
    .click();
  const save = dialog.getByRole("button", { name: "Guardar plantilla" });
  const name = dialog.getByLabel("Nombre de plantilla");
  const top = dialog.getByLabel("Riot ID en plantilla TOP");
  await name.fill("Validación LAS");
  await top.fill("Ejemplo #LBL");
  await dialog.getByLabel("Frecuencia de actualización").selectOption("12");
  await expect(save).toBeEnabled();
  await save.click();
  await expect(dialog.getByLabel("Plantillas guardadas")).toHaveValue(
    "Validación LAS",
  );
  await dialog
    .getByRole("button", { name: "Actualizar plantilla guardada" })
    .click();
  await expect(dialog.getByRole("status")).toContainText(
    "Riot simulado sin red",
  );
  await expect(
    dialog.getByRole("button", { name: "Reanudar sincronización" }),
  ).toBeEnabled();
  await p.setViewportSize({ width: 1600, height: 900 });
  await p.screenshot({ path: "test-results/live-scouting.png" });
  await dialog.getByRole("button", { name: "Activar plantilla rival" }).click();
  await dialog.getByLabel("Plantilla", { exact: true }).selectOption("rival");
  await expect(dialog.getByLabel("Jugador", { exact: true })).toContainText(
    "Ejemplo#LBL",
  );
  await p.keyboard.press("Escape");
  await expect(
    p.getByRole("button", { name: "Meta", exact: true }),
  ).toBeVisible();
});
