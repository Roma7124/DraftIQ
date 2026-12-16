import { test, expect } from "@playwright/test";
test("draft, pools y persistencia", async ({ page: p }) => {
  const errors: string[] = [];
  p.on("pageerror", (e) => errors.push(e.message));
  await p.goto("/");
  const click = (name: string) =>
    p.getByRole("button", { name, exact: true }).click();
  const grid = p.locator(".champions button.tile:enabled");
  await expect(grid).toHaveCount(173);
  for (const [width, height] of [
    [1920, 1080],
    [1600, 900],
    [1366, 768],
    [1280, 720],
  ]) {
    await p.setViewportSize({ width, height });
    expect(
      await p.evaluate(
        () =>
          document.body.scrollWidth <= innerWidth &&
          document.body.scrollHeight <= innerHeight &&
          [...document.querySelectorAll("aside,section")].every(
            (x) => x.scrollHeight <= x.clientHeight + 1,
          ),
      ),
    ).toBe(true);
  }
  expect(await grid.first().evaluate((el) => el.clientHeight)).toBeGreaterThan(
    75,
  );
  await p.screenshot({ path: "test-results/inicio.png" });
  await click("Equipo y pools");
  await p.getByLabel("Riot ID").fill("PruebaØ#TAG");
  for (const [i, g] of ["S", "A", "B", "C", "?"].entries()) {
    await p.locator("section button").nth(i).click();
    await grid.nth(i).click();
    await expect(grid.nth(i).locator("b")).toHaveText(g);
  }
  await click("Guardar equipo");
  await p.getByText("Equipo y pools").waitFor();
  await p.reload();
  await click("Equipo y pools");
  await expect(p.getByLabel("Riot ID")).toHaveValue("PruebaØ#TAG");
  await expect(p.locator(".champions b")).toHaveText(["S", "A", "B", "C", "?"]);
  await click("Cancelar");
  await p.keyboard.press("/");
  await p.keyboard.type("aatrox");
  await expect(grid).toHaveCount(1);
  await p.keyboard.press("Enter");
  await p.keyboard.press("Enter");
  await expect(grid).toHaveCount(172);
  await p.keyboard.press("Control+z");
  await expect(grid).toHaveCount(173);
  for (const box of await p.locator("nav").getByRole("checkbox").all()) {
    await box.click();
    await expect(box).not.toBeChecked();
  }
  const side = p.getByLabel("Mi lado");
  await expect(p.getByLabel("Primer pick")).toHaveCount(0);
  const picks = ["B1", "R1", "R2", "B2", "B3", "R3", "R4", "B4", "B5", "R5"];
  for (const color of ["Rojo", "Azul"]) {
    await side.selectOption(color);
    await expect(p.locator("aside." + color + " h2")).toHaveText(
      "Nuestro equipo",
    );
    await expect(p.locator("aside.Azul .bans .active")).toHaveCount(1);
    await expect(p.locator("section h2")).toContainText(
      color === "Azul" ? "Azul / Nosotros" : "Azul / Rival",
    );
    await expect(p.locator("footer div")).toHaveText([
      "BAN 1",
      "BAN 2",
      "BAN 3",
      "BAN 4",
      "BAN 5",
      "BAN 6",
      ...picks.slice(0, 6),
      "BAN 13",
      "BAN 14",
      "BAN 15",
      "BAN 16",
      ...picks.slice(6),
    ]);
    let index = 0;
    for (let i = 0; i < 20; i++) {
      if ((i >= 6 && i < 12) || i >= 16) {
        const label = picks[index++];
        const team = label.startsWith("B") ? "Azul" : "Rojo";
        await expect(
          p.locator("aside." + team + " .picks .active b"),
        ).toHaveText(label);
        await expect(p.locator("section h2")).toContainText("PICK " + label);
        await expect(p.locator("section h2")).toContainText(
          team === color ? "Nosotros" : "Rival",
        );
      }
      await grid.first().click();
      await expect(p.locator("footer img")).toHaveCount(i + 1);
    }
    await expect(p.getByText("✓ Draft completo")).toBeVisible();
    await expect(p.locator("footer .pick-code")).toHaveText(picks);
    await expect(p.locator("aside.Rojo .picks .slot").last()).toContainText(
      "R5",
    );
    if (color === "Rojo") {
      await p.screenshot({ path: "test-results/rojo.png" });
      p.once("dialog", (d) => d.accept());
      await click("Reiniciar");
      await expect(side).toBeEnabled();
    }
  }
  const order = await p
    .locator("footer img")
    .evaluateAll((xs) => xs.map((x) => x.getAttribute("alt")));
  await p.locator(".picks select").first().selectOption("MID");
  await expect(p.locator(".picks select").first()).toHaveValue("MID");
  await p.reload();
  await expect(p.locator(".picks select").first()).toHaveValue("MID");
  expect(
    await p
      .locator("footer img")
      .evaluateAll((xs) => xs.map((x) => x.getAttribute("alt"))),
  ).toEqual(order);
  await p.screenshot({ path: "test-results/final.png" });
  p.once("dialog", (d) => d.accept());
  await click("Reiniciar");
  await expect(grid).toHaveCount(173);
  expect(errors).toEqual([]);
});
