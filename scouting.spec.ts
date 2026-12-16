import { test, expect } from "@playwright/test";
test("plantillas, filtros y ficha sin alterar el draft", async ({
  page: p,
}) => {
  p.setDefaultTimeout(5000);
  const click = (name: string) =>
    p.getByRole("button", { name, exact: true }).click();
  await p.route("**/api/personal", (r) => {
    const q = r.request().postDataJSON();
    return r.fulfill({
      json:
        q.side === "rival"
          ? { available: false }
          : {
              available: true,
              cutoff: Date.now(),
              now: Date.now(),
              patches: ["16.22"],
              rows:
                q.queue === 440
                  ? []
                  : [
                      {
                        id: "266",
                        role: "TOP",
                        n: 2,
                        wins: 1,
                        wr: 50,
                        last: Date.now(),
                        activity: [1, 2, 2],
                      },
                    ],
            },
    });
  });
  await p.goto("/");
  await click("Scouting");
  await expect(p.getByLabel("Cola personal")).toHaveValue("420");
  await expect(p.getByLabel("Periodo personal")).toHaveValue("90");
  await expect(p.getByLabel("Rol observado")).toHaveValue("TOP");
  await expect(p.locator(".hrows")).toContainText("WR 50.0%");
  for (const [width, height] of [
    [1280, 720],
    [1366, 768],
    [1600, 900],
    [1920, 1080],
  ]) {
    await p.setViewportSize({ width, height });
    expect(
      await p
        .locator(".scout")
        .evaluate((d) => d.scrollWidth <= d.clientWidth + 1),
    ).toBeTruthy();
  }
  await p.getByLabel("Cola personal").selectOption("440");
  await p.getByLabel("Periodo personal").selectOption("0");
  await expect(p.locator(".hist")).toContainText("Sin partidas");
  await p.getByLabel("Plantilla", { exact: true }).selectOption("rival");
  await p.getByLabel("Riot ID de scouting").fill("TestRival#TAG");
  await click("Asignar o intercambiar");
  await expect(p.locator(".hist")).toContainText("Sin historial local");
  await click("Cerrar");
  await p.reload();
  await click("Scouting");
  await p.getByLabel("Plantilla", { exact: true }).selectOption("rival");
  await expect(p.getByLabel("Jugador", { exact: true })).toContainText(
    "TestRival",
  );
  await click("Cerrar");
  const count = await p.locator("footer img").count();
  await p.getByLabel("Consultar Aatrox", { exact: true }).click();
  await p.locator(".individual summary").click();
  await p.getByLabel("Jugador", { exact: true }).selectOption("TOP");
  await expect(p.locator(".individual")).toContainText("N 2");
  expect(
    await p
      .locator(".individual strong")
      .evaluate((el) => el.scrollWidth <= el.clientWidth + 1),
  ).toBeTruthy();
  await expect(p.locator(".profile")).toBeVisible();
  await p.keyboard.press("Escape");
  await expect(p.locator("footer img")).toHaveCount(count);
});

test("Scouting conserva la aplicación con un servidor anterior al Sprint 5", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/api/state", async (route) => {
    const response = await route.fetch();
    const state = await response.json();
    delete state.bench;
    delete state.rival;
    delete state.links;
    await route.fulfill({ response, json: state });
  });
  const click = (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  await page.goto("/");
  await click("Scouting");
  await expect(page.getByRole("alert")).toContainText("Reinicia DraftIQ-Next");
  await click("Cerrar");
  await click("Meta");
  await click("Simulador");
  await expect(page.locator(".tile").first()).toBeVisible();
  expect(errors).toEqual([]);
});
