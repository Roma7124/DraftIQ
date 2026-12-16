import { useEffect, useState } from "react";
import type { Catalog } from "./app";
import { fraction } from "./conditional";

type Pool = {
  player: string;
  manual_grade: string | null;
  verified: boolean;
  provisional: string | null;
};
type Relation = {
  role: string;
  other: number;
  other_role: string;
  type: "direct" | "indirect" | "synergy";
  n: number;
  wins: number;
  losses: number;
  wr: number;
  delta_a: number;
  base_a: { n: number; wr: number };
  hypothesis: boolean;
  interval: [number, number];
};
type Evidence = {
  legal: boolean;
  used: string | null;
  blocked: boolean;
  ban: boolean;
  focus_ours: boolean;
  priority: {
    presence_count: number;
    picks: number;
    bans: number;
    roles: Record<string, number>;
  } | null;
  priority_n: {
    presence: number;
    picks: number;
    bans: number;
    role_games: number;
  };
  target: string;
  source: string;
  version: string;
  patches: string[];
  league: string | null;
  side: string | null;
  cutoff: string | null;
  since: string | null;
  period: [string | null, string | null];
  eligible: number;
  rows: Relation[];
  ours: Record<string, Pool>;
  rival: Record<string, Pool>;
  positions: string[];
  fearless_dependency: boolean;
  fearless_horizon: number | null;
  fixed_role: string | null;
};
const windows = {
  target: "Parche objetivo",
  "3patch": "Últimos 3 parches",
  "5patch": "Últimos 5 parches",
  "90d": "Últimos 90 días",
  "180d": "Últimos 180 días",
};
const groups = {
  direct: "Counters directos",
  indirect: "Enfrentamientos indirectos",
  synergy: "Sinergias",
};
export type RelationWindow = keyof typeof windows;
type Sort = "n" | "wr" | "delta_a";

export function DraftContext({
  id,
  partner,
  ch,
  rev,
  league,
  training,
  window,
  changeWindow,
  close,
  version,
}: {
  id: string;
  partner?: string;
  ch: Catalog["champions"];
  rev: number;
  league: string | null;
  training: boolean;
  window: RelationWindow;
  changeWindow: (w: RelationWindow) => void;
  close: () => void;
  version?: string;
}) {
  const [sort, S] = useState<Sort>("n");
  const [result, R] = useState<{
    key: string;
    data?: Evidence;
    error?: string;
  }>();
  const params = new URLSearchParams({
    rev: String(rev),
    window,
    training: String(training),
  });
  if (league) params.set("league", league);
  if (partner) params.set("partner", partner);
  const url = "/api/draft-context/" + encodeURIComponent(id) + "?" + params;
  const key = url + (version ?? "");
  useEffect(() => {
    const c = new AbortController();
    fetch(url, { signal: c.signal })
      .then(async (r) => {
        const body = await r.json();
        if (!r.ok)
          throw Error(
            typeof body.detail === "string"
              ? body.detail
              : "Evidencia no disponible",
          );
        if (!c.signal.aborted) R({ key, data: body });
      })
      .catch((e: Error) => {
        if (!c.signal.aborted) R({ key, error: e.message });
      });
    return () => c.abort();
  }, [key, url]);
  const d = result?.key === key ? result.data : undefined;
  const fmt = (x: number) => x.toFixed(1);
  const sorted = (rows: Relation[]) =>
    [...rows].sort((a, b) => b[sort] - a[sort] || b.n - a.n);
  const pool = (p: Pool) =>
    p.manual_grade
      ? (p.verified ? "Confirmado " : "Manual pendiente/no admitido ") +
        p.manual_grade
      : p.provisional
        ? "Propuesta " + p.provisional
        : "Sin declaración";
  const above = d?.rows.filter((r) => r.n > 2 && r.delta_a > 0).length ?? 0;
  const below = d?.rows.filter((r) => r.n > 2 && r.delta_a < 0).length ?? 0;
  const fragile = d?.rows.filter((r) => r.n <= 2).length ?? 0;
  const ownAvailable =
    d &&
    Object.keys(d.ours).filter(
      (role) =>
        d.ours[role].verified &&
        ["S", "A", ...(training ? ["B"] : [])].includes(
          d.ours[role].manual_grade ?? "",
        ),
    );
  return (
    <section aria-label="Evidencia del campeón" className="draftContext">
      <header>
        <strong>
          {ch[id]?.name || id}
          {partner && " + " + (ch[partner]?.name || partner)} · Consulta sin
          seleccionar
        </strong>
        <label>
          Ventana de relaciones{" "}
          <select
            value={window}
            onChange={(e) => changeWindow(e.target.value as RelationWindow)}
          >
            {Object.entries(windows).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <button onClick={close}>Cerrar evidencia</button>
      </header>
      {!d ? (
        <p role="status">
          {result?.key === key ? result.error : "Cargando evidencia…"}
        </p>
      ) : (
        <div className="contextBody">
          {partner && (
            <p>
              Coexistencia por roles, sin orden ni frecuencia por rotación. La
              factibilidad conjunta pertenece al panel Parejas.
            </p>
          )}
          <p>
            <b>Tablero:</b>{" "}
            {d.legal
              ? "Legal"
              : d.blocked
                ? "Bloqueado por Full Fearless"
                : d.used === "pick"
                  ? "Ya seleccionado"
                  : "Ya baneado"}{" "}
            ·{" "}
            {d.fixed_role
              ? "Posición fijada " + d.fixed_role
              : "Posiciones con respaldo y sin bloqueo manual: " +
                (d.positions.join(", ") || "sin evidencia")}
            {!d.fixed_role &&
              " · Consulta la factibilidad exacta en Ver alternativas."}
          </p>
          <p>
            <b>Prioridad · {d.target}:</b>{" "}
            {d.priority ? (
              <>
                Presencia{" "}
                {fraction(d.priority.presence_count, d.priority_n.presence)} ·
                Picks {fraction(d.priority.picks, d.priority_n.picks)} · Bans{" "}
                {fraction(d.priority.bans, d.priority_n.bans)}
                {" · Picks por rol: "}
                {Object.entries(d.priority.roles)
                  .filter(([, n]) => n > 0)
                  .map(([r, n]) => r + " " + n + "/" + d.priority_n.role_games)
                  .join(", ") || "sin evidencia"}
              </>
            ) : (
              " Sin datos"
            )}
          </p>
          <p>
            <b>Confort de nuestro equipo:</b>{" "}
            {Object.entries(d.ours)
              .map(([r, p]) => r + " " + pool(p))
              .join(" · ") || "Sin información"}
          </p>
          {d.ban && (
            <ul className="banMotives" aria-label="Motivos de ban">
              <li>
                <b>Meta:</b>{" "}
                {d.priority?.bans
                  ? "Bans observados en el objetivo; ver denominador arriba."
                  : "Sin bans observados en la muestra."}
              </li>
              <li>
                <b>Protección:</b>{" "}
                {!d.focus_ours && d.rows.some((r) => r.type !== "synergy")
                  ? "Ver cruces contra nuestros picks desde la perspectiva del campeón baneable."
                  : "Sin evidencia aplicable para nuestros picks."}
              </li>
              <li>
                <b>Pool rival:</b>{" "}
                {Object.entries(d.rival)
                  .filter(([, p]) => p.verified)
                  .map(([r, p]) => r + " " + pool(p))
                  .join(", ") ||
                  "Sin declaración rival confirmada; no se infiere intención ni experiencia."}
              </li>
              <li>
                <b>Denegación por posición:</b>{" "}
                {!d.focus_ours && d.positions.length
                  ? d.positions.join(", ") +
                    " · hipótesis, no intención del rival."
                  : "Sin evidencia de posición rival aplicable."}
              </li>
              <li>
                <b>Ruptura de sinergias:</b>{" "}
                {!d.focus_ours && d.rows.some((r) => r.type === "synergy")
                  ? "Ver coexistencia con picks rivales; no prueba que el rival planee esa pareja."
                  : "Sin pareja rival respaldada."}
              </li>
              <li>
                <b>Coste:</b>{" "}
                {ownAvailable?.length
                  ? "Quita una opción confirmada propia en " +
                    ownAvailable.join(", ") +
                    " para esta partida."
                  : "Sin coste confirmado en nuestros pools para este campeón."}{" "}
                El ban ordinario no genera un bloqueo Fearless futuro.
              </li>
            </ul>
          )}
          {d.fearless_dependency && (
            <p>
              Full Fearless: opción necesaria en el horizonte teórico hasta G
              {d.fearless_horizon}; no garantiza disponibilidad.
            </p>
          )}
          <p>
            <b>Lectura de la evidencia:</b>{" "}
            {above && below
              ? "Señales descriptivas contradictorias."
              : above
                ? "Hay asociaciones por encima de la base."
                : below
                  ? "Hay asociaciones por debajo de la base."
                  : "Sin señales direccionales fuera de muestras frágiles."}
            {fragile > 0 &&
              " " + fragile + " cruces con N ≤ 2; no concluyentes."}
          </p>
          <p>
            <b>Relaciones:</b> {d.source} · {d.version} ·{" "}
            {d.league || "Todas las ligas"} · {d.side || "Ambos lados"} ·{" "}
            {d.eligible} partidas elegibles.{" "}
            {d.patches.join(", ") || "Sin parches"} ·{" "}
            {d.period[0] || "Sin inicio"} → {d.period[1] || "Sin fin"} · cierre
            observado {d.cutoff || "no disponible"}
            {d.since ? " · límite inferior " + d.since : ""}.
          </p>
          <label>
            Orden descriptivo{" "}
            <select value={sort} onChange={(e) => S(e.target.value as Sort)}>
              <option value="n">Tamaño de muestra</option>
              <option value="wr">WR</option>
              <option value="delta_a">Delta</option>
            </select>
          </label>
          <small>
            {" "}
            El orden solo afecta estas tablas. Δ descriptivo; Wilson 95 % del
            WR, no del delta. Asociación, no causalidad.
          </small>
          {Object.entries(groups).map(([type, title]) => {
            const rows = sorted(d.rows.filter((x) => x.type === type));
            return (
              <section key={type} aria-label={title}>
                <h3>{title}</h3>
                {rows.length ? (
                  <div className="contextTable">
                    <table>
                      <thead>
                        <tr>
                          <th>Pareja y roles</th>
                          <th>N · W/L</th>
                          <th>WR</th>
                          <th>Base (N)</th>
                          <th>Δ pp</th>
                          <th>Wilson 95 %</th>
                        </tr>
                      </thead>
                      <tbody>
                        {rows.map((r) => (
                          <tr key={[r.other, r.role, r.other_role].join("-")}>
                            <td>
                              {r.role} / {ch[String(r.other)]?.name || r.other}{" "}
                              {r.other_role}
                              {r.hypothesis && " · hipótesis"}
                              {r.n <= 2 && " · muestra frágil"}
                              {r.n <= 2 && " · muestra frágil"}
                            </td>
                            <td>
                              {r.n} · {r.wins}/{r.losses}
                            </td>
                            <td>{fmt(r.wr)}%</td>
                            <td>
                              {fmt(r.base_a.wr)}% ({r.base_a.n})
                            </td>
                            <td>
                              {r.delta_a > 0 ? "+" : ""}
                              {fmt(r.delta_a)}
                            </td>
                            <td>{r.interval.map(fmt).join("–")}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p>
                    Sin observaciones aplicables. No equivale a evidencia
                    negativa.
                  </p>
                )}
              </section>
            );
          })}
        </div>
      )}
    </section>
  );
}
