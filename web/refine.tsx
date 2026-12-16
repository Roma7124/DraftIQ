import { useRef, useEffect, useState } from "react";
import type { State, Player, Catalog } from "./app";
import "./refine.css";
type Champs = Catalog["champions"];
type Proposal = {
  stable: boolean;
  id: string;
  grade: string;
  n: number;
  total: number;
  wins: number;
  days: number;
  active: number;
  recent: number;
  start: string;
  last: string;
  interval: number[];
};
function useModal() {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return ref;
}
export function PoolReview({
  player,
  role,
  roles,
  selectRole,
  rev,
  ch,
  change,
  close,
}: {
  player: Player;
  role: string;
  roles: string[];
  selectRole: (role: string) => void;
  rev: number;
  ch: Champs;
  change: (p: Partial<Player>) => void;
  close: () => void;
}) {
  const ref = useModal();
  const [response, set] = useState<{
    role: string;
    rev: number;
    rows: Proposal[] | null;
  }>();
  const data =
    response?.role === role && response.rev === rev ? response.rows : undefined;
  const [selection, setSelection] = useState<{
    role: string;
    grades: Record<string, string>;
  }>();
  const selected = selection?.role === role ? selection.grades : {};
  function select(id: string, grade: string) {
    const next = { ...selected };
    if (grade) next[id] = grade;
    else delete next[id];
    setSelection({ role, grades: next });
  }
  useEffect(() => {
    const c = new AbortController();
    fetch("/api/proposals/" + role + "?rev=" + rev, { signal: c.signal })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((rows) => {
        if (!c.signal.aborted) set({ role, rev, rows });
      })
      .catch(() => {
        if (!c.signal.aborted) set({ role, rev, rows: null });
      });
    return () => c.abort();
  }, [role, rev]);
  const decisions = player.suggestions?.[role] || {};
  const pending =
    data?.filter(
      (x) =>
        x.grade !== "?" && !player.pool[x.id] && !decisions[x.id] && ch[x.id],
    ) || [];
  function update(next: Record<string, string>) {
    change({ suggestions: { ...player.suggestions, [role]: next } });
  }
  const confirmedGrade = (id: string) =>
    player.status === "CONFIRMED" || player.confirmed?.includes(id);
  function confirm(grades: Record<string, string>) {
    const pool = { ...player.pool };
    const confirmed = new Set(player.confirmed || []);
    const next = { ...decisions };
    for (const [id, value] of Object.entries(grades)) {
      if (
        player.pool[id] ||
        decisions[id] === "dismiss" ||
        !data?.some((x) => x.id === id) ||
        !["S", "A", "B"].includes(value)
      )
        continue;
      pool[id] = value;
      confirmed.add(id);
      delete next[id];
    }
    change({
      pool,
      confirmed: [...confirmed],
      suggestions: { ...player.suggestions, [role]: next },
    });
    setSelection(undefined);
  }
  return (
    <dialog ref={ref} className="refine" onClose={close}>
      <button onClick={close}>Cerrar</button>
      <small>SOLOQ · 90 DÍAS · {role}</small>
      <h2>{player.name} · Propuestas de pool</h2>
      <p>
        Reciente = último tercio de días activos en este rol. S indica liderazgo
        persistente, A uso sostenido y B práctica reciente. El WR no determina
        la categoría. Wilson 95% describe incertidumbre del WR.
      </p>
      <p>
        Aceptar guarda una propuesta provisional. Confirmar la convierte en
        manual. Pulsa Guardar equipo al salir para conservar los cambios.
      </p>
      <div className="reviewTools">
        <select
          aria-label="Jugador de la revisión"
          value={role}
          onChange={(e) => selectRole(e.target.value)}
        >
          {roles.map((r) => (
            <option key={r}>{r}</option>
          ))}
        </select>
        <button
          disabled={!data || !Object.keys(selected).length}
          onClick={() => confirm(selected)}
        >
          Confirmar selección ({Object.keys(selected).length})
        </button>
        <button
          disabled={!pending.length}
          onClick={() =>
            update({
              ...decisions,
              ...Object.fromEntries(pending.map((x) => [x.id, x.grade])),
            })
          }
        >
          Aceptar pendientes ({pending.length})
        </button>
        <label>
          <input
            type="checkbox"
            checked={!!player.use_suggestions}
            onChange={(e) => change({ use_suggestions: e.target.checked })}
          />{" "}
          Usar aceptadas en Personalizado
        </label>
      </div>
      <details>
        <summary>Categorías manuales y acceso a Torneo</summary>
        {Object.entries(player.pool).map(([id, g]) => (
          <div key={id} className="advRole">
            {ch[id]?.name || id} · Manual {g} ·{" "}
            {confirmedGrade(id) ? "Confirmada" : "Pendiente"} ·{" "}
            {confirmedGrade(id) && ["S", "A", "B"].includes(g)
              ? g === "B"
                ? "Torneo con Admitir B"
                : "Torneo"
              : "Sin acceso a Torneo"}
            {!confirmedGrade(id) && ["S", "A", "B"].includes(g) && (
              <button
                onClick={() =>
                  change({
                    confirmed: [...new Set([...(player.confirmed || []), id])],
                  })
                }
              >
                Confirmar manual
              </button>
            )}
          </div>
        ))}
      </details>
      {data === null
        ? "Historial no disponible"
        : !data
          ? "Consultando…"
          : !data.length
            ? "Sin historial de este rol"
            : null}
      {data?.map((x) => {
        const manual = player.pool[x.id],
          decision = decisions[x.id],
          accepted = decision && decision !== "dismiss",
          selectable =
            !manual && decision !== "dismiss" && (accepted || x.grade !== "?"),
          value = selected[x.id] || (accepted ? decision : x.grade);
        return (
          <div className="proposal" key={x.id}>
            <div>
              {selectable && (
                <input
                  type="checkbox"
                  aria-label={"Seleccionar " + (ch[x.id]?.name || x.id)}
                  checked={!!selected[x.id]}
                  onChange={(e) => select(x.id, e.target.checked ? value : "")}
                />
              )}
              <b>
                {ch[x.id]?.name || x.id} · {role}
              </b>
              <br />
              Propuesta {x.grade} · {x.n}/{x.total} partidas
              <br />
              Última {x.last}
              <br />
              {x.grade !== "?" &&
                (x.stable
                  ? "Se mantiene al quitar una partida"
                  : "Sensible a una partida")}
            </div>
            <div>
              {x.days}/{x.active} días activos · {x.recent} desde {x.start}
              <br />
              {x.wins}V/{x.n - x.wins}D · WR {((100 * x.wins) / x.n).toFixed(1)}
              % · IC {x.interval.map((v) => v.toFixed(1)).join("–")}%
            </div>
            <div>
              {manual ? (
                <b>
                  Manual {manual} ·{" "}
                  {confirmedGrade(x.id)
                    ? "Confirmado"
                    : "Pendiente de confirmar"}
                </b>
              ) : decision === "dismiss" ? (
                <button
                  onClick={() => {
                    const next = { ...decisions };
                    delete next[x.id];
                    update(next);
                  }}
                >
                  Recuperar descartada
                </button>
              ) : accepted ? (
                <>
                  <select
                    aria-label={"Categoría provisional " + x.id}
                    value={decision}
                    onChange={(e) =>
                      update({ ...decisions, [x.id]: e.target.value })
                    }
                  >
                    {["S", "A", "B"].map((g) => (
                      <option key={g}>{g}</option>
                    ))}
                  </select>
                  <button onClick={() => confirm({ [x.id]: decision })}>
                    Confirmar
                  </button>
                </>
              ) : x.grade === "?" ? (
                "Sin continuidad suficiente"
              ) : (
                <button
                  onClick={() => update({ ...decisions, [x.id]: x.grade })}
                >
                  Aceptar
                </button>
              )}
              {selected[x.id] && selectable && (
                <select
                  aria-label={"Categoría a confirmar " + x.id}
                  value={value}
                  onChange={(e) => select(x.id, e.target.value)}
                >
                  {["S", "A", "B"].map((g) => (
                    <option key={g}>{g}</option>
                  ))}
                </select>
              )}
              {!manual &&
                decision !== "dismiss" &&
                (accepted || x.grade !== "?") && (
                  <button
                    onClick={() => update({ ...decisions, [x.id]: "dismiss" })}
                  >
                    Descartar
                  </button>
                )}
            </div>
          </div>
        );
      })}
    </dialog>
  );
}
type Member = {
  id: string;
  label: string;
  manual: boolean;
  role: string | null;
  options: string[];
  evidence: Record<string, [boolean, number, number]>;
  player: string | null;
  pool: string;
  verified: boolean;
  provisional?: string | null;
  provisional_active?: boolean;
  manual_grade?: string | null;
  personal?: { n: number; wins: number };
  priority: number[];
};
type Comparison = {
  a: string | null;
  b: string | null;
  role?: string;
  pair: null | {
    botlane: boolean;
    n: number;
    wins: number;
    wr: number;
    delta_a: number;
    delta_b: number;
    base_a: { n: number; wr?: number };
    base_b: { n: number; wr?: number };
  };
};
export type Report = {
  teams: Member[][];
  matches: Comparison[];
  duos: Comparison[][];
  coverage: null | {
    cutoff: string;
    filters: { patches: string[]; league: string | null; side: string | null };
    n: { presence: number; picks: number; bans: number };
  };
};
export function reportFilters(rev: number, query: string) {
  const params = new URLSearchParams(query);
  return {
    rev,
    patches: params.has("patch") ? params.getAll("patch") : null,
    league: params.get("league"),
    role: params.get("role"),
    mode: params.get("mode") || "personal",
    side: params.get("side"),
    target: params.has("target"),
  };
}
export function useProjection(s: State, query: string, version?: string) {
  const [result, Z] = useState<{ key: string; report: Report }>();
  const body = JSON.stringify(reportFilters(s.rev, query));
  const key = body + version;
  useEffect(() => {
    if (s.series?.finished || !s.history.some((x) => x.op === "pick")) return;
    const c = new AbortController();
    fetch("/api/projection", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body,
      signal: c.signal,
    })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((report) => {
        if (!c.signal.aborted) Z({ key, report });
      })
      .catch(() => {
        if (!c.signal.aborted) Z(undefined);
      });
    return () => c.abort();
  }, [s, key, body]);
  if (s.series?.finished) return s.series.games.at(-1)?.report as Report;
  return result?.key === key ? result.report : undefined;
}
function sample(n: number, d: number) {
  return d
    ? n + "/" + d + " (" + ((100 * n) / d).toFixed(1) + "%)"
    : "sin datos";
}
function delta(value: number, n: number, wr?: number) {
  return (
    <span>
      Δ {value > 0 ? "+" : ""}
      {value.toFixed(1)} pp · base WR {wr == null ? "—" : wr.toFixed(1) + "%"} ·
      N {n}
    </span>
  );
}
export function FinalReport({
  report: d,
  ch,
  ours,
  historical,
}: {
  historical?: () => void;
  report?: Report;
  ch: Champs;
  ours: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (historical) ref.current?.showModal();
  }, [historical]);
  const cov = d?.coverage;
  function pair(x: Comparison) {
    const v = x.pair;
    return (
      <div className="evidenceRow" key={x.role || x.a + "-" + x.b}>
        <b>
          {x.role ? x.role + " · " : ""}
          {v?.botlane ? "Botlane · " : ""}
          {x.a ? ch[x.a]?.name : "?"} / {x.b ? ch[x.b]?.name : "?"}
        </b>
        {v ? (
          <>
            <div>
              {v.wins}V/{v.n - v.wins}D · WR {v.wr.toFixed(1)}% · N {v.n}
            </div>
            <div>
              {delta(v.delta_a, v.base_a.n, v.base_a.wr)} /{" "}
              {delta(v.delta_b, v.base_b.n, v.base_b.wr)}
            </div>
            <div>
              {v.n <= 2
                ? "Muestra de " + v.n + " · no permite concluir una tendencia."
                : "Diferencias observadas · no acreditan causalidad."}
            </div>
          </>
        ) : (
          <div>
            Sin evidencia comparable ·{" "}
            {!x.a || !x.b ? "rol pendiente" : "sin muestra comparable"}
          </div>
        )}
      </div>
    );
  }
  return (
    <>
      {!historical && (
        <button className="on" onClick={() => ref.current?.showModal()}>
          Analizar draft
        </button>
      )}
      <dialog ref={ref} className="refine" onClose={historical}>
        <button onClick={() => ref.current?.close()}>Cerrar</button>
        <small>ANÁLISIS POST-DRAFT</small>
        <h2>Composiciones y cobertura</h2>
        {!d ? (
          "Análisis no disponible"
        ) : (
          <>
            <p>
              {cov
                ? "Oracle’s Elixir · " +
                  cov.filters.patches.join(", ") +
                  " · " +
                  (cov.filters.league || "Todas las ligas") +
                  " · Corte " +
                  cov.cutoff?.slice(0, 10)
                : "Sin cobertura competitiva"}
            </p>
            <p>
              Prioridad por presencia, picks y bans ·{" "}
              {cov?.filters.side || "Ambos lados"} · Todos los roles. Confort
              manual y SoloQ 90 días por posición. Los roles auto son
              provisionales.
            </p>
            <div className="twoSides">
              {d.teams.map((team, i) => (
                <div key={i}>
                  <h3>
                    {i
                      ? "Rival · " + (ours === "Azul" ? "Rojo" : "Azul")
                      : "Nuestro equipo · " + ours}
                  </h3>
                  {team.map((x) => (
                    <div className="evidenceRow" key={x.id}>
                      <b>
                        {x.label} · {ch[x.id].name} · {x.role || "?"}{" "}
                        {x.manual ? "manual" : x.role ? "auto" : ""}
                      </b>{" "}
                      {x.options.length > 1
                        ? " · Flex " + x.options.join("/")
                        : ""}
                      <div>
                        {x.player || "Jugador desconocido"} ·{" "}
                        {x.manual_grade
                          ? "Manual " + x.manual_grade
                          : x.pool !== "?"
                            ? "Manual " + x.pool
                            : "Sin categoría manual"}
                        {x.verified
                          ? " confirmado"
                          : x.provisional
                            ? " · Propuesta " +
                              x.provisional +
                              (x.provisional_active === false
                                ? " (no aplicada)"
                                : "")
                            : ""}{" "}
                        ·{" "}
                        {x.personal
                          ? x.personal.wins + "/" + x.personal.n + " victorias"
                          : "sin historial aplicable"}
                      </div>
                      {cov && (
                        <div>
                          Pres. {sample(x.priority[0], cov.n.presence)} · Picks{" "}
                          {sample(x.priority[1], cov.n.picks)} · Bans{" "}
                          {sample(x.priority[2], cov.n.bans)}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              ))}
            </div>
            <h3>
              Enfrentamientos · {d.matches.filter((x) => x.pair).length}/5 con
              datos
            </h3>
            <p>
              Ambos lados históricos. W/L y WR desde el primer campeón. Cada
              diferencia compara con la base del campeón correspondiente, en el
              mismo orden. Las asociaciones no prueban ventaja causal. Las
              muestras pequeñas limitan la interpretación.
            </p>
            {d.matches.map(pair)}
            <div className="twoSides">
              {d.duos.map((team, i) => (
                <div key={i}>
                  <h3>
                    Sinergias {i ? "rivales" : "propias"} ·{" "}
                    {team.filter((x) => x.pair).length}/10
                  </h3>
                  {team.map(pair)}
                </div>
              ))}
            </div>
          </>
        )}
      </dialog>
    </>
  );
}
