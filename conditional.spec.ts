import { expect, test } from "@playwright/test";

test("Syndra, ordinales de respuesta y parejas reconstruidas en LCP", async ({
  page: p,
}) => {
  const errors: string[] = [];
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("dialog", (d) => d.accept());
  const trigger = p.locator(".conditionalLaunch");
  const sheet = p.locator(".conditionalPanel[open]");
  const count = p.locator("footer img");
  const reset = async () => {
    await p.getByRole("button", { name: "Reiniciar", exact: true }).click();
    await expect(count).toHaveCount(0);
  };
  let n = 0;
  async function play(...names: string[]) {
    for (const name of names) {
      await p.locator("button.tile[title='" + name + "']").click();
      await expect(count).toHaveCount(++n);
    }
  }
  async function inspect(label: string, expected: string) {
    await expect(trigger).toContainText(label);
    await trigger.click();
    await expect(sheet).toContainText(expected);
    await expect(count).toHaveCount(n);
  }
  async function close() {
    await p.keyboard.press("Escape");
    await expect(sheet).toHaveCount(0);
    await expect(count).toHaveCount(n);
  }
  await p.goto("/");
  await expect(trigger).toBeVisible();
  await p.getByLabel("Modo de alternativas").selectOption("meta");
  for (const check of await p.locator("nav input").all()) {
    if (await check.isChecked()) await check.click();
    await expect(check).not.toBeChecked();
  }
  await play("Naafiri", "Nocturne", "Akali", "Vi", "Lulu", "Caitlyn", "Syndra");
  await inspect("R1 + R2", "Solo ordinal por equipo");
  await expect(sheet).toContainText("Renata Glasc");
  await expect(sheet).toContainText("Kalista");
  for (const [width, height] of [
    [1280, 720],
    [1366, 768],
    [1920, 1080],
    [1600, 900],
  ]) {
    await p.setViewportSize({ width, height });
    expect(
      await p
        .locator(".rotationScroll")
        .evaluate((e) => e.scrollWidth <= e.clientWidth + 1),
    ).toBeTruthy();
    expect(
      await p
        .locator(".advice")
        .evaluate((e) => e.scrollWidth <= e.clientWidth + 1),
    ).toBeTruthy();
  }
  await p.screenshot({ path: "test-results/conditional-syndra.png" });
  await close();
  await play("Kalista");
  await inspect("R2", "Responde con Kalista");
  await expect(sheet.locator(".singleRow")).toHaveCount(2);
  await expect(sheet).toContainText("Renata Glasc");
  await p.screenshot({ path: "test-results/conditional-r2.png" });
  await close();
  await p.keyboard.press("Control+z");
  await expect(count).toHaveCount(--n);
  await expect(trigger).toContainText("R1 + R2");
  await reset();
  n = 0;
  await p.locator("details:has(.patchMenu) summary").click();
  await p
    .locator(".patchMenu label")
    .filter({ hasText: "16.22" })
    .locator("input")
    .check();
  await p.keyboard.press("Escape");
  await p.getByLabel("Liga", { exact: true }).selectOption("LCP");
  await play(
    "Renata Glasc",
    "Nautilus",
    "Jax",
    "Lee Sin",
    "Ezreal",
    "Qiyana",
    "Cassiopeia",
  );
  await inspect("R1 + R2", "LCP Promotion");
  await expect(sheet).toContainText("Seraphine");
  await expect(sheet).toContainText("Jarvan IV");
  await p.screenshot({ path: "test-results/conditional-lcp.png" });
  await close();
  await play("Jarvan IV", "Seraphine");
  await inspect("B2 + B3", "LCP Promotion");
  await expect(sheet).toContainText("Naafiri");
  await close();
  await play(
    "Olaf",
    "Naafiri",
    "Ashe",
    "Lulu",
    "Camille",
    "Leona",
    "Rumble",
    "Ambessa",
  );
  await expect(trigger).toContainText("B4 + B5");
  await p.locator(".champions").evaluate((e) => (e.scrollTop = 0));
  await p.screenshot({ path: "test-results/conditional-draft.png" });
  await inspect("B4 + B5", "LCP Promotion");
  await expect(sheet).toContainText("Ziggs");
  await close();
  await play("Shen", "Ziggs");
  await inspect("R5", "Galio");
  await close();
  await reset();
  for (const box of await p.locator("nav input").all()) {
    if (!(await box.isChecked())) await box.click();
    await expect(box).toBeChecked();
  }
  expect(errors).toEqual([]);
});
