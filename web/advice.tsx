import { useEffect, useRef, useState } from "react";
import type { Catalog, State } from "./app";
import {
  ConditionalAdvice,
  SelectionFrequency,
  fraction,
  type Conditional,
} from "./conditional";
import { AdviceExplorer, type Explorer } from "./adviceExplorer";
import "./advice.css";
type RefRow = { id: string; name: string; count: number; total: number };
type Pair = {
  other: number;
  role: string;
  other_role: string;
  type: string;
  n: number;
  wins: number;
  delta_a: number;
  stable: boolean;
  known: boolean;
  interval: number[];
  base_a: { wr: number; n: number };
};
type Item = RefRow & {
  reason: string;
  roleTotal: number;
  secondary: number;
  secondaryTotal: number;
  risk: string[];
  follow?: boolean;
  intentRole?: string;
  usedRelation?: Pair | null;
  reserve?: { role: string; options: string[]; singleLoss: string[] };
  context: Pair[];
  options: {
    role: string;
    grade: string;
    provisional: boolean;
    source?: string;
    sample: number;
    personal?: { n: number; wins: number; wr: number };
  }[];
};
const diagnosisLabels: Record<string, string> = {
  FEARLESS_LIMIT: "Fearless reduce las opciones confirmadas",
  NO_POSITION_CANDIDATES: "Posición sin candidatos disponibles",
  CONFIRMED_POOL_EMPTY:
    "Pool confirmado sin opciones disponibles para alguna posición",
  COMMITTED_OUTSIDE_POOL: "Pick manual comprometido fuera del pool activo",
  NO_STATISTICAL_EVIDENCE: "Falta evidencia estadística",
  COMPOSITION_IMPOSSIBLE:
    "No se puede completar la composición con las opciones actuales",
};
type Report = {
  receipt?: string;
  diagnosis?: { codes: string[]; positions: string[]; committed: string[] };
  explorer?: Explorer;
  conditional?: Conditional;
  personalization?: "confirmed" | "training" | "support" | "explore";
  items: Item[];
  baseline: RefRow[];
  patches: string[];
  cutoff: string;
  warnings: string[];
  consecutive: boolean;
};
const notes: Record<string, string> = {
  NO_COMPLETION: "Sin composición completa viable con las opciones respaldadas",
  NO_ASSIGNMENT: "Sin asignación compatible para los picks actuales",
  NO_SCOUT: "Sin historial del objetivo",
  UNKNOWN_ROLE: "Hay roles abiertos sin evidencia",
  CONFIRMED_ONLY: "Solo pools confirmados",
  TARGET_EMPTY: "Sin partidas del parche objetivo",
  NO_FOLLOW: "Continuación sin verificar",
  INSUFFICIENT: "Sin alternativas respaldadas",
  PERSONAL_OFFLINE: "Historial no disponible",
  NO_GAMES: "Sin partidas",
  SINGLE_LEAGUE: "Una sola liga",
  EXCLUSIONS: "Hay partidas excluidas",
  MISSING_PATCH: "Cobertura incompleta",
};
export function Advice({
  s,
  ch,
  query,
  version,
  modeState,
  trainingState,
  inspectDraft,
  offer,
  accept,
}: {
  modeState: [string, (v: string) => void];
  trainingState: [boolean, (v: boolean) => void];
  inspectDraft: (id: string, partner?: string) => void;
  offer: (receipt?: string) => void;
  accept: (id: string, receipt: string) => void;
  s: State;
  ch: Catalog["champions"];
  query: string;
  version?: string;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [policy, setPolicy] = useState("baseline");
  const [relationWindow, setRelationWindow] = useState("target");
  const [mode, M] = modeState,
    [training, T] = trainingState,
    [active, A] = useState("");
  const [result, Z] = useState<{
    key: string;
    data?: Report;
    error?: string;
  }>();
  const params = new URLSearchParams(query);
  if (s.scope) {
    for (const f of ["league", "side", "role"] as const) {
      const value = s.scope[f];
      if (value) params.set(f, value);
      else params.delete(f);
    }
  }
  const turn = s.turns[s.history.length],
    pick = turn.op === "pick",
    metric = pick ? "Presencia" : "Bans";
  const target =
    s.scope?.target ?? (mode === "tournament" || params.has("target"));
  const body = JSON.stringify({
    rev: s.rev,
    policy,
    relation_window: relationWindow,
    capture: true,
    mode,
    training,
    target,
    patches: target || !params.has("patch") ? null : params.getAll("patch"),
    role: params.get("role"),
    league: params.get("league"),
    side: params.get("side"),
  });
  const key = body + (version ?? "");
  useEffect(() => {
    const ctrl = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const r = await fetch("/api/recommendations", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body,
          signal: ctrl.signal,
        });
        if (!r.ok)
          throw Error(
            r.status === 422 && target
              ? "Revisa el parche objetivo en Meta"
              : r.status === 409
                ? "Recarga el draft"
                : "Alternativas no disponibles",
          );
        const data = await r.json();
        if (!ctrl.signal.aborted) Z({ key, data });
      } catch (e) {
        if (!ctrl.signal.aborted) Z({ key, error: (e as Error).message });
      }
    }, 80);
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [key, body]);
  const d = result?.key === key ? result.data : undefined;
  useEffect(() => {
    offer(d?.receipt);
    return () => offer(undefined);
  }, [d, offer]);
  const partner = ["R2", "B3", "B5"].includes(turn.pickLabel || "")
    ? ch[s.history.at(-1)?.id || ""]?.name
    : undefined;
  const x = d?.items.find((v) => v.id === active) ?? d?.items[0];
  const open = (id = "") => {
    A(id);
    dialog.current?.showModal();
  };
  const label = (row: Pair) =>
    row.type === "synergy"
      ? "Aliado"
      : row.type === "direct"
        ? "Directo"
        : "Indirecto";
  const msg =
    result?.key !== key
      ? "Consultando…"
      : result?.error || "Sin alternativas respaldadas";
  return (
    <div className="advice">
      <small>Recomendaciones experimentales</small>
      <select
        aria-label="Modo de alternativas"
        value={mode}
        onChange={(e) => M(e.target.value)}
      >
        <option value="meta">Meta puro</option>
        <option value="personal">Personalizado</option>
        <option value="tournament">Torneo</option>
      </select>
      <details className="advancedAdvice">
        <summary>Avanzado{policy !== "baseline" ? " · " + policy : ""}</summary>
        <select
          aria-label="Política experimental"
          value={policy}
          onChange={(e) => setPolicy(e.target.value)}
        >
          <option value="baseline">Vigente</option>
          <option value="A">A · Intenciones</option>
          <option value="B">B · Reserva</option>
        </select>
        {policy !== "baseline" && (
          <select
            aria-label="Evidencia de la política"
            value={relationWindow}
            onChange={(e) => setRelationWindow(e.target.value)}
          >
            <option value="target">Objetivo</option>
            <option value="3patch">3 parches</option>
            <option value="5patch">5 parches</option>
            <option value="90d">90 días</option>
            <option value="180d">180 días</option>
          </select>
        )}
      </details>
      {mode !== "meta" && (
        <label>
          <input
            type="checkbox"
            checked={training}
            onChange={(e) => T(e.target.checked)}
          />{" "}
          Admitir B
        </label>
      )}
      {d?.conditional && (
        <ConditionalAdvice
          data={d.conditional}
          ch={ch}
          inspectPair={inspectDraft}
          scope={[
            (target ? "Objetivo " : "Parche ") + d.patches.join(", "),
            "Corte " + (d.cutoff?.slice(0, 10) || "desconocido"),
            params.get("league") || "Todas las ligas",
            "Lado histórico " +
              ({ Blue: "azul", Red: "rojo" }[params.get("side") ?? ""] ||
                "ambos"),
            "Rol candidato " + (params.get("role") || "todos"),
            turn.ours ? "Nuestro turno" : "Turno rival",
          ].join(" · ")}
        />
      )}
      {d?.items.length ? (
        d.items.map((i) => (
          <button key={i.id} className="alt" onClick={() => open(i.id)}>
            <img src={"/icons/" + ch[i.id].icon} alt="" />
            <div>
              <b>{partner ? partner + " + " + i.name : i.name}</b>
              <span>
                {i.intentRole ||
                  i.options.map((o) => o.role).join("/") ||
                  "Rol abierto"}
                {" · "}
                {i.options
                  .filter((o) => !i.intentRole || o.role === i.intentRole)
                  .some((o) => o.source === "confirmed")
                  ? " Pool " +
                    i.options
                      .filter(
                        (o) =>
                          o.source === "confirmed" &&
                          (!i.intentRole || o.role === i.intentRole),
                      )
                      .map((o) => o.grade)
                      .filter((g, j, a) => a.indexOf(g) === j)
                      .join("/")
                  : i.options.some((o) => o.provisional)
                    ? "Provisional"
                    : "Sin confort confirmado"}
              </span>
              <span title={i.reason}>
                {i.reason}
                {i.reserve?.singleLoss.length
                  ? " · Reserva frágil"
                  : i.risk?.length
                    ? " · Coste propio"
                    : ""}
              </span>
            </div>
          </button>
        ))
      ) : (
        <span>
          {d?.personalization === "explore"
            ? d.warnings.includes("NO_COMPLETION")
              ? "Sin composición completa viable"
              : "Sin respaldo personal · Explora el meta"
            : msg}
        </span>
      )}
      {d?.explorer && (
        <AdviceExplorer
          key={key}
          data={d.explorer}
          conditional={d.conditional}
          pick={pick}
        />
      )}
      {!!d?.diagnosis?.codes.length && (
        <small
          title={d.diagnosis.codes.map((k) => diagnosisLabels[k]).join(" · ")}
        >
          {d.items.length
            ? "Revisar diagnóstico"
            : diagnosisLabels[d.diagnosis.codes[0]]}
        </small>
      )}
      <button className="compareDraft" onClick={() => open()}>
        Comparar · Meta
      </button>
      <dialog ref={dialog} className="adviceDialog">
        <button onClick={() => dialog.current?.close()}>Cerrar</button>
        <small>
          {turn.ours ? "Nuestro turno" : "Turno rival"} ·{" "}
          {turn.pickLabel || "BAN FASE " + turn.phase}
          {d?.consecutive ? " · Pick consecutivo" : ""}
        </small>
        <h2>{pick ? "Opciones de selección" : "Opciones de bloqueo"}</h2>
        {x && (
          <button
            onClick={() => {
              dialog.current?.close();
              inspectDraft(x.id);
            }}
          >
            Consultar evidencia de {x.name}
          </button>
        )}
        {x && d?.receipt && (
          <button
            onClick={() => {
              dialog.current?.close();
              accept(x.id, d.receipt!);
            }}
          >
            Usar recomendación · {x.name}
          </button>
        )}
        {!!x?.risk.length && (
          <p>
            Coste propio: reduce opciones disponibles en {x.risk.join(", ")}{" "}
            para esta partida. Un ban ordinario no se acumula en Fearless.
          </p>
        )}
        {x?.reserve && (
          <p>
            Hipótesis: reservar {x.reserve.role} deja {x.reserve.options.length}{" "}
            opciones confirmadas con composición viable;{" "}
            {x.reserve.singleLoss.length} pérdidas individuales impedirían
            completarla.
          </p>
        )}
        {x?.usedRelation && (
          <p>
            Evidencia utilizada: {x.usedRelation.type} · {x.usedRelation.wins}/
            {x.usedRelation.n}
            {" · Δ "}
            {x.usedRelation.delta_a.toFixed(1)} pp · asociación descriptiva.
          </p>
        )}
        {!d ? (
          <p>{msg}</p>
        ) : (
          <>
            <p>
              Oracle’s Elixir · {target ? "Objetivo" : "Parche"}{" "}
              {d.patches.join(", ")} · Corte {d.cutoff?.slice(0, 10)} ·{" "}
              {params.get("league") || "Todas las ligas"} ·{" "}
              {params.get("side") || "Ambos lados"} ·{" "}
              {params.get("role") || "Todos los roles"}
            </p>
            {d.personalization && d.personalization !== "confirmed" && (
              <p>
                {d.personalization === "training"
                  ? "Entrenamiento confirmado · Se admitió B"
                  : "Personalización provisional · Sin S/A confirmados viables para este turno"}
              </p>
            )}
            {d.diagnosis?.codes.map((k) => (
              <p key={k}>{diagnosisLabels[k]}</p>
            ))}
            {!!d.diagnosis?.positions.length && (
              <p>Posiciones · {d.diagnosis.positions.join(", ")}</p>
            )}
            {!!d.diagnosis?.committed.length && (
              <p>
                Picks ya comprometidos ·{" "}
                {d.diagnosis.committed
                  .map((id) => ch[id]?.name || id)
                  .join(", ")}
              </p>
            )}
            <p>
              Perspectivas independientes · El orden no predice victorias. Las
              posiciones abiertas se evalúan sin fijarlas.
            </p>
            <div className="advTabs">
              {d.items.map((i) => (
                <button
                  key={i.id}
                  className={x === i ? "on" : ""}
                  onClick={() => A(i.id)}
                >
                  {i.name}
                </button>
              ))}
            </div>
            {x && (
              <>
                <h2>
                  {x.name} · {x.reason}
                </h2>
                <p>
                  {metric} {fraction(x.count, x.total)} ·{" "}
                  {pick ? "Bans" : "Presencia"}{" "}
                  {fraction(x.secondary, x.secondaryTotal)} · Sin filtro de rol
                </p>
                {d.conditional && (
                  <SelectionFrequency id={x.id} data={d.conditional} />
                )}
                <p>
                  {pick ? "Roles posibles" : "Posibles roles del objetivo"} ·
                  Picks por rol / partidas elegibles
                </p>
                {!x.options.length && <p>Rol sin confirmar</p>}
                {x.options.map((o) => (
                  <div className="advRole" key={o.role}>
                    <b>{o.role}</b> {fraction(o.sample, x.roleTotal)}
                    {mode !== "meta" && (
                      <>
                        {" "}
                        · Pool {o.grade}
                        {o.provisional ? " (provisional)" : ""} · SoloQ 90 d{" "}
                        {o.personal
                          ? o.personal.wins +
                            "/" +
                            o.personal.n +
                            " victorias · WR " +
                            o.personal.wr.toFixed(1) +
                            "%"
                          : "sin muestra local"}
                      </>
                    )}
                  </div>
                ))}
                {x.follow && (
                  <p>
                    Existe otra selección compatible para el siguiente turno.
                  </p>
                )}
                {!pick && (
                  <p>
                    Las relaciones se leen desde el campeón que se bloquearía,
                    en el equipo objetivo.
                  </p>
                )}
                <div className="advSides">
                  {[true, false].map((pro) => (
                    <div key={String(pro)}>
                      <b>{pro ? "A favor" : "En contra"}</b>
                      {!pro && x.risk.length > 0 && (
                        <p>
                          También bloquea confort del equipo que banea en{" "}
                          {x.risk.join(", ")}.
                        </p>
                      )}
                      {x.context
                        .filter((v) => (pro ? v.delta_a > 0 : v.delta_a < 0))
                        .map((v) => (
                          <p key={[v.role, v.other, v.other_role].join("-")}>
                            {v.role} · {label(v)} {ch[v.other]?.name}{" "}
                            {v.other_role}
                            {v.known ? "" : " (hipótesis)"}
                            <br />
                            {fraction(v.wins, v.n)} vs. base{" "}
                            {v.base_a.wr.toFixed(1)}% (N {v.base_a.n}) · Δ{" "}
                            {v.delta_a.toFixed(1)} pp
                            <br />
                            Wilson 95%{" "}
                            {v.interval.map((n) => n.toFixed(1)).join("–")}% ·{" "}
                            {v.stable
                              ? "Signo estable al retirar una partida"
                              : "Evidencia frágil"}
                          </p>
                        ))}
                      {!x.context.some((v) =>
                        pro ? v.delta_a > 0 : v.delta_a < 0,
                      ) && <p>Sin diferencia observada en esta dirección.</p>}
                    </div>
                  ))}
                </div>
                <p>
                  Asociaciones históricas por escenario. Las muestras pequeñas y
                  la dependencia entre partidas limitan la interpretación.
                  Wilson solo describe incertidumbre. ? indica dominio
                  desconocido.
                </p>
              </>
            )}
            {d.warnings.length > 0 && (
              <p className="caution">
                {d.warnings.map((w) => notes[w] || w).join(" · ")}
              </p>
            )}
            <h3>Referencia de meta · {metric} ↓</h3>
            <p>
              Solo legalidad y filtros históricos. Puede incluir roles ocupados
              o jugadores con categoría C.
            </p>
            <div className="advTabs">
              {d.baseline.map((b) => (
                <div key={b.id}>
                  <b>{b.name}</b>
                  <br />
                  {fraction(b.count, b.total)}
                </div>
              ))}
              {!d.baseline.length && "Sin muestra"}
            </div>
          </>
        )}
      </dialog>
    </div>
  );
}
