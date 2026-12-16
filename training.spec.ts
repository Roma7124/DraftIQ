import { test, expect } from "@playwright/test";
import type { State } from "./web/app";

test("BO5 Full Fearless, rival automático, historial y recuperación", async ({
  page: p,
}) => {
  test.setTimeout(210000);
  p.setDefaultTimeout(7000);
  const errors: string[] = [];
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("dialog", (d) => d.accept());
  const button = (name: string) => p.getByRole("button", { name, exact: true });
  const click = (name: string) => button(name).click();
  const state = async (): Promise<State> =>
    (await p.request.get("/api/state")).json();
  const count = p.locator("footer img");
  const mode = p.getByLabel("Control del rival");
  const side = p.getByLabel("Mi lado");
  await p.goto("/");
  await expect(button("Series")).toBeVisible();
  const previous = await state();
  await click("Series");
  await p.getByLabel("Nombre de serie").fill("Práctica · Full Fearless");
  await p.getByLabel("Formato de serie").selectOption("5");
  await p.getByRole("checkbox", { name: "Full Fearless" }).check();
  await click("Crear serie");
  await expect(p.locator(".seriesScore")).toContainText("BO5");
  await click("Cerrar");
  await side.selectOption("Rojo");
  await expect(side).toHaveValue("Rojo");
  for (const box of await p.locator("nav input").all())
    if (await box.isChecked()) {
      await box.click();
      await expect(box).not.toBeChecked();
    }
  await mode.selectOption("auto");
  await click("Pausar");
  await expect(button("Reanudar")).toBeVisible();
  await p.waitForTimeout(1000);
  await expect(count).toHaveCount(0);
  await click("Reanudar");
  await expect(count).toHaveCount(1);
  await click("↶ Deshacer · Ctrl Z");
  await expect(count).toHaveCount(0);
  await expect(button("Reanudar")).toBeVisible();
  await mode.selectOption("manual");
  await expect(mode).toHaveValue("manual");
  await mode.selectOption("auto");
  let automatic = 0,
    aligned = 0,
    interventions = 0;
  const used = new Set<string>();
  const modal = p.locator(".seriesModal");
  for (let i = 0; i < 5; i++) {
    if (i) {
      const color = i % 2 ? "Azul" : "Rojo";
      await side.selectOption(color);
      await expect(side).toHaveValue(color);
      await expect(p.locator(".lockedPick:disabled")).toHaveCount(i * 10);
      await click("Reanudar");
    }
    await expect(button("Pausar")).toBeVisible();
    const start = await state();
    expect(start.blocked.sort()).toEqual([...used].sort());
    for (let n = 0; n < 20; n++) {
      if (!start.turns[n].ours) {
        await p.waitForFunction(
          (n) =>
            document.querySelectorAll("footer img").length > n ||
            !!document
              .querySelector("nav button.on")
              ?.textContent?.includes("Reanudar"),
          n,
        );
        if ((await count.count()) > n) continue;
        await expect(p.locator(".trainingEvidence")).toContainText(
          "Sin evidencia",
        );
        interventions++;
      }
      const label = start.turns[n].pickLabel;
      if (label && ["R1", "B2", "B4"].includes(label)) {
        await expect(p.locator(".duoLaunch")).toContainText(label);
        const live = await state();
        const response = await p.request.post("/api/recommendations", {
          data: { rev: live.rev, mode: "personal" },
        });
        expect(response.ok()).toBeTruthy();
        const { conditional } = await response.json();
        expect(conditional.turn).toBe(label);
        const unavailable = new Set([
          ...live.blocked,
          ...live.history.map((x) => x.id),
        ]);
        for (const duo of conditional.pairs) {
          expect(new Set(duo.ids).size).toBe(2);
          for (const id of duo.ids) expect(unavailable.has(id)).toBe(false);
        }
      }
      await p.locator(".tile:enabled").first().click();
      await p.waitForFunction(
        (n) => document.querySelectorAll("footer img").length > n,
        n,
      );
      if (!start.turns[n].ours) await click("Reanudar");
    }
    await expect(count).toHaveCount(20);
    const done = await state();
    expect(new Set(done.history.map((x) => x.id)).size).toBe(20);
    for (const x of done.history) {
      expect(start.blocked).not.toContain(x.id);
      if (x.op === "pick") used.add(x.id);
      if (x.decision) {
        expect(x.ours).toBe(false);
        expect(x.decision.evidence).toContain("OE");
        automatic++;
        if (x.id === x.decision.baseline) aligned++;
      }
    }
    expect(used.size).toBe((i + 1) * 10);
    if (i === 2) {
      await p.reload();
      await expect(count).toHaveCount(20);
      expect(await state()).toEqual(done);
    }
    if (i === 4) {
      await expect(p.getByLabel(/^Posición /).first()).toBeVisible();
      await p.locator(".champions").evaluate((el) => (el.scrollTop = 0));
      await p.waitForTimeout(500);
      await p.screenshot({ path: "test-results/bo5-draft.png" });
    }
    await click("Registrar resultado");
    await expect(modal).toContainText("Pools disponibles");
    if (i === 4) {
      for (const [width, height] of [
        [1920, 1080],
        [1600, 900],
        [1366, 768],
        [1280, 720],
      ]) {
        await p.setViewportSize({ width, height });
        expect(
          await modal.evaluate((d) => d.scrollWidth <= d.clientWidth + 1),
        ).toBeTruthy();
      }
      await p.setViewportSize({ width: 1600, height: 900 });
      await modal
        .getByRole("button", { name: "Factibilidad Full Fearless" })
        .click();
      await expect(modal.locator(".fearlessOutlook")).toContainText(
        "40 bloqueos reales",
      );
      await expect(modal.locator(".fearlessOutlook")).toContainText(
        "no garantiza disponibilidad futura",
      );
      await p.screenshot({ path: "test-results/fearless-outlook.png" });
      await modal
        .getByRole("button", { name: "Factibilidad Full Fearless" })
        .click();
      await p.screenshot({ path: "test-results/bo5-locks.png" });
    }
    await click(i % 2 ? "Ganó el rival" : "Ganó nuestro equipo");
    await expect(
      button("G" + (i + 1) + (i % 2 ? " · Derrota" : " · Victoria")),
    ).toBeVisible();
    if (i < 4) await click("Cerrar");
  }
  expect(automatic + interventions).toBe(50);
  expect(automatic).toBeGreaterThan(0);
  const done = await state();
  expect(done.series?.score).toEqual([3, 2]);
  expect(done.series?.finished).toBe(true);
  console.log(
    "BO5 · picks, acciones automáticas, iguales a referencia, intervenciones",
    used.size,
    automatic,
    aligned,
    interventions,
  );
  await modal
    .locator(".seriesDecision")
    .first()
    .evaluate((el) => el.scrollIntoView({ block: "center" }));
  await p.screenshot({ path: "test-results/bo5-decisions.png" });
  await click("G1 · Victoria");
  await click("Análisis G1");
  await expect(p.locator(".refine[open] .evidenceRow")).toHaveCount(35);
  await p.screenshot({ path: "test-results/bo5-analysis.png" });
  await p.locator(".refine[open] button").first().click();
  await click("Guardar serie");
  await expect(modal).toContainText("Serie guardada");
  await click("Reiniciar serie");
  await expect(modal).toContainText("Actual · G1");
  await click("Continuar");
  await expect(modal).toContainText("Finalizada");
  await click("Draft individual");
  await expect(modal.locator(".seriesHeading")).toContainText(
    "Draft individual",
  );
  await click("Cerrar");
  expect((await state()).history).toEqual(previous.history);
  expect((await state()).team).toEqual(previous.team);
  expect(errors).toEqual([]);
});
