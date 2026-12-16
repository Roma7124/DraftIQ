import { expect, test } from "@playwright/test";

test("políticas experimentales y laboratorio sin alterar el draft", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByText("Avanzado", { exact: true }).click();
  const select = page.getByLabel("Política experimental");
  await expect(select).toHaveValue("baseline");
  const state = () => page.request.get("/api/state").then((r) => r.json());
  const before = await state();
  for (const policy of ["A", "B", "baseline"]) {
    const response = page.waitForResponse(
      (r) =>
        r.url().endsWith("/api/recommendations") &&
        r.request().postDataJSON().policy === policy,
    );
    await select.selectOption(policy);
    expect((await response).ok()).toBeTruthy();
  }
  expect(await state()).toEqual(before);
  await page.getByRole("button", { name: "Meta", exact: true }).click();
  await page
    .getByRole("button", { name: "Laboratorio · comparar campeones" })
    .click();
  const lab = page.locator("dialog.draftLab");
  await lab.getByLabel("Campeón A").selectOption("51");
  await lab.getByLabel("Campeón B").selectOption("111");
  await lab.getByLabel("Parche del laboratorio").selectOption("16.20");
  await expect(lab).toContainText("Prioridad en 16.20");
  await lab.getByLabel("Ventana del laboratorio").selectOption("3patch");
  await expect(lab).toContainText("Sinergia: ADC / SUP");
  expect(await state()).toEqual(before);
  await lab.getByRole("button", { name: "Cerrar laboratorio" }).click();
  await page.getByRole("button", { name: "Simulador", exact: true }).click();
  await expect(select).toHaveValue("baseline");
  await expect(select).toBeHidden();
});
