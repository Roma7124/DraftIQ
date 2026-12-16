import { test, expect } from "@playwright/test";
test("Relaciones en Meta y draft", async ({ page: p }) => {
  p.setDefaultTimeout(5000);
  await p.goto("/");
  const click = (name: string) =>
    p.getByRole("button", { name, exact: true }).click();
  const open = () => click("Counters y sinergias");
  const cards = p.locator(".pairs article");
  const mode = p.getByLabel("Relación", { exact: true });
  await click("Meta");
  await p.getByPlaceholder("Buscar en el meta").fill("vi");
  await p.getByRole("button", { name: /^Vi · Picks/ }).click();
  const start = Date.now();
  await open();
  await expect(cards.first()).toContainText("W/L");
  console.log("Meta click to visible relationships ms", Date.now() - start);
  const counts = (await cards.locator("strong").allTextContents()).map((t) =>
    Number(t.split(" ")[1]),
  );
  expect(counts).toEqual([...counts].sort((a, b) => b - a));
  for (const [width, height] of [
    [1920, 1080],
    [1600, 900],
    [1366, 768],
    [1280, 720],
  ]) {
    await p.setViewportSize({ width, height });
    expect(
      await p
        .locator(".profile")
        .evaluate((el) => el.scrollWidth <= el.clientWidth + 1),
    ).toBeTruthy();
  }
  await p.screenshot({ path: "test-results/relaciones-meta.png" });
  await mode.selectOption("direct");
  await expect(cards.first()).toContainText("Directo");
  await mode.selectOption("botlane");
  await expect(cards).toHaveCount(0);
  await p.goto("/");
  await expect(p.locator(".tile").first()).toBeVisible();
  if (await p.locator("footer img").count()) {
    p.once("dialog", (d) => d.accept());
    await click("Reiniciar");
    await expect(p.locator("footer img")).toHaveCount(0);
  }
  for (const check of await p.locator("nav input").all())
    if (await check.isChecked()) await check.click();
  for (let i = 1; i <= 9; i++) {
    const name = ["Ryze", "Vi", "Ashe"][i - 7];
    if (name) await p.locator('.tile[title="' + name + '"]').click();
    else await p.locator(".tile:enabled").first().click();
    await expect(p.locator("footer img")).toHaveCount(i);
  }
  await p.locator(".Rojo .picks img").first().click();
  await open();
  await expect(mode).toHaveValue("draft");
  await expect(p.locator(".pairs")).toContainText("Aliado");
  await expect(p.locator(".pairs")).toContainText("Rival");
  await expect(cards).toHaveCount(2);
  await expect(cards.first()).toContainText("N 2");
  await p.setViewportSize({ width: 1600, height: 900 });
  await p.screenshot({ path: "test-results/relaciones-draft.png" });
  await p.keyboard.press("Escape");
  await p.getByLabel("Posición Vi", { exact: true }).selectOption("SUP");
  await p.locator(".Rojo .picks img").first().click();
  await open();
  await expect(p.locator(".pairs")).toContainText("Sin datos");
  await p.keyboard.press("Escape");
  await expect(p.locator("footer img")).toHaveCount(9);
  p.once("dialog", (d) => d.accept());
  await click("Reiniciar");
  await expect(p.locator("footer img")).toHaveCount(0);
});
