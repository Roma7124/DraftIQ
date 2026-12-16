import {
  useState,
  useEffect,
  useRef,
  useLayoutEffect,
  useCallback,
} from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
import "./refine.css";
import {
  SeriesDialog,
  type Game,
  type SeriesInfo,
  type Decision,
} from "./series";
import {
  PoolReview,
  FinalReport,
  useProjection,
  type Report,
  reportFilters,
} from "./refine";
import { Advice } from "./advice";
import { DraftContext, type RelationWindow } from "./draftContext";
import { History } from "./history";
import { DraftLab } from "./draftLab";
import type { DraftAudit } from "./decisionHistory";
import { useMeta, Filters, Preview, Profile, MetaPage, compare } from "./meta";
type Turn = {
  op: "pick" | "ban";
  ours: boolean;
  phase: number;
  pickLabel?: string;
  decision?: Decision;
};
export type Player = {
  confirmed?: string[];
  suggestions?: Record<string, Record<string, string>>;
  use_suggestions?: boolean;
  name: string;
  status: string;
  pool: Record<string, string>;
};
export type State = {
  scope?: {
    patches: string[];
    league: string | null;
    side: string | null;
    role: string | null;
    target: boolean;
  } | null;
  rev: number;
  automatic: boolean;
  paused: boolean;
  pause_reason: string | null;
  saved: SeriesInfo[];
  series: SeriesInfo | null;
  blocked: string[];
  rival: Record<string, Player>;
  bench: Record<"team" | "rival", Record<string, Player>>;
  team: Record<string, Player>;
  name: string;
  history: (Turn & { id: string; role: string | null; audit?: DraftAudit })[];
  turns: Turn[];
  config: {
    side: string;
    confirmPick: boolean;
    confirmBan: boolean;
  };
};
export type Catalog = {
  version: string;
  sha256: string;
  champions: Record<string, { name: string; icon: string }>;
};
const grades: Record<string, string> = {
  S: "Confort",
  A: "Competitivo",
  B: "En entrenamiento",
  C: "No disponible",
  "?": "Sin clasificar",
};
async function api(path: string, body?: object) {
  const r = await fetch(
    "/api/" + path,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {},
  );
  const json = await r.json();
  if (!r.ok)
    throw Error(
      typeof json.detail === "string"
        ? json.detail
        : "Revisa los Riot ID (nombre#tag) y la plantilla",
    );
  return json;
}
function App({ initial, cat }: { initial: State; cat: Catalog }) {
  const [s, set] = useState(initial),
    [edit, E] = useState<State | null>(null),
    [role, R] = useState("TOP"),
    [grade, G] = useState("S"),
    [filter, F] = useState(""),
    [query, Q] = useState(""),
    [choice, C] = useState(""),
    [err, X] = useState(""),
    [busy, B] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const m = useMeta(),
    [meta, setMeta] = useState(false);
  const [lab, showLab] = useState(false);
  const [seriesOpen, openSeries] = useState(false);
  const [archive, showArchive] = useState<Game>();
  const writing = useRef(false);
  const displayedAdvice = useRef<string | undefined>(undefined);
  const explicitAdvice = useRef<{ id: string; receipt: string } | null>(null);
  const offer = useCallback((receipt?: string) => {
    displayedAdvice.current = receipt;
  }, []);

  const [scout, scouting] = useState(false);
  const adviceMode = useState("personal"),
    training = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (m.dialog) dialog.current?.showModal();
    else dialog.current?.close();
  }, [m.dialog]);
  const [legal, L] = useState(false);
  const [contextId, inspectDraft] = useState("");
  const [contextPartner, setPartner] = useState<string>();
  function showContext(id: string, partner?: string) {
    inspectDraft(id);
    setPartner(partner);
  }
  const [relationWindow, changeWindow] = useState<RelationWindow>("target");

  const { history: h, config: c, turns } = s,
    n = h.length,
    t = turns[n],
    ch = cat.champions,
    roles = Object.keys(s.team),
    player = edit?.team[role];
  const [reviewPool, showPool] = useState(false);
  const scopeQuery = new URLSearchParams(m.query);
  scopeQuery.set("mode", adviceMode[0]);
  if (adviceMode[0] === "tournament") {
    scopeQuery.delete("patch");
    scopeQuery.set("target", "1");
  }
  const scopeOptions = {
    ...reportFilters(s.rev, scopeQuery.toString()),
    mode: adviceMode[0],
    training: training[0],
  };
  const projection = useProjection(s, scopeQuery.toString(), m.data?.version);
  const side = (ours: boolean) =>
    ours ? c.side : c.side === "Azul" ? "Rojo" : "Azul";
  const series = s.series,
    finished = !!series?.finished;
  const blocked = new Set(s.blocked || []);
  const autoTurn = !!(t && !t.ours && s.automatic && !s.paused);
  const available = (id: string) =>
    !autoTurn && !blocked.has(id) && !h.some((x) => x.id === id);
  const lastDecision = [...h].reverse().find((x) => x.decision)?.decision;
  const scarce =
    series && !finished
      ? roles.filter(
          (r) =>
            Object.entries(s.team[r].pool).filter(
              ([id, g]) =>
                ["S", "A", "B"].includes(g) &&
                !blocked.has(id) &&
                !h.some((x) => x.id === id),
            ).length <= 1,
        )
      : [];
  const openManager = () => {
    X("");
    openSeries(true);
  };
  function trainingCommand(cmd: object) {
    const filters =
      "op" in cmd && ["finish", "step"].includes(String(cmd.op))
        ? scopeOptions
        : undefined;
    return save({ training: { ...cmd, filters } });
  }
  useEffect(() => {
    if (
      !autoTurn ||
      busy ||
      err ||
      seriesOpen ||
      edit ||
      scout ||
      meta ||
      legal ||
      m.dialog
    )
      return;
    const timer = setTimeout(() => trainingCommand({ op: "step" }), 850);
    return () => clearTimeout(timer);
  }, [
    autoTurn,
    s.rev,
    m.query,
    adviceMode[0],
    busy,
    err,
    seriesOpen,
    edit,
    scout,
    meta,
    legal,
    m.dialog,
  ]);
  const confirm = t?.op === "pick" ? c.confirmPick : c.confirmBan;
  async function save(data: object) {
    if (busy || writing.current) return;
    writing.current = true;
    B(true);
    X("");
    try {
      set(await api("state", { rev: s.rev, ...data }));
      E(null);
      Q("");
      C("");
    } catch (e) {
      X(String(e));
    } finally {
      writing.current = false;
      B(false);
    }
  }
  function action(op: string, id = "", position?: string) {
    const accepted =
      explicitAdvice.current?.id === id &&
      explicitAdvice.current.receipt === displayedAdvice.current;
    explicitAdvice.current = null;
    return save({
      advice_receipt:
        op === "pick" || op === "ban" ? displayedAdvice.current : undefined,
      accept_advice: accepted,
      action: { op, id, role: position || null, ours: t?.ours ?? false },
      scope_options: scopeOptions,
    });
  }
  function change(p: Partial<Player>) {
    if (edit && player)
      E({ ...edit, team: { ...edit.team, [role]: { ...player, ...p } } });
  }
  function choose(id: string, receipt?: string) {
    explicitAdvice.current = receipt ? { id, receipt } : null;
    if (player) {
      const pool = { ...player.pool };
      if (pool[id] === grade) delete pool[id];
      else pool[id] = grade;
      const confirmed = (
        player.status === "CONFIRMED"
          ? Object.keys(player.pool)
          : player.confirmed || []
      ).filter((c) => c !== id);
      change({ pool, status: "DRAFT", confirmed });
    } else if (t && available(id)) {
      if (confirm) C(id);
      else action(t.op, id);
    }
  }
  const norm = (x: string) => x.toLowerCase().replace(/[^a-z0-9]/g, "");
  const ids = Object.keys(ch)
    .filter(
      (id) =>
        norm(ch[id].name).includes(norm(query)) &&
        (edit || !filter || s.team[filter].pool[id]),
    )
    .filter(
      (id) =>
        edit ||
        !m.filters.role ||
        !m.data?.n.picks ||
        m.data.rows[id]?.picks > 0,
    )
    .sort((a, b) =>
      edit
        ? ch[a].name.localeCompare(ch[b].name)
        : compare(a, b, ch, m.data, m.order, m.order !== "name"),
    );
  useLayoutEffect(() => {
    function key(e: KeyboardEvent) {
      if (
        seriesOpen ||
        finished ||
        scout ||
        meta ||
        m.dialog ||
        legal ||
        document.querySelector("details[open], dialog[open]")
      )
        return;
      if (
        !edit &&
        !e.ctrlKey &&
        !e.altKey &&
        e.key.toLowerCase() === "i" &&
        !(e.target instanceof HTMLInputElement) &&
        !(e.target instanceof HTMLSelectElement) &&
        (m.hover || choice)
      ) {
        e.preventDefault();
        m.D(m.hover || choice);
        return;
      }
      if (e.key === "Escape") {
        if (contextId) {
          inspectDraft("");
          return;
        }
        Q("");
        C("");
        input.current?.blur();
      }
      if (e.key === "/" && (!edit || e.target === document.body)) {
        e.preventDefault();
        input.current?.select();
      }
      if (edit || busy) return;
      if (e.ctrlKey && e.key.toLowerCase() === "z" && n) {
        e.preventDefault();
        action("undo");
      }
      if (
        e.key === "Enter" &&
        !e.repeat &&
        t &&
        (e.target === input.current || e.target === document.body)
      ) {
        e.preventDefault();
        const id = ids.find(available);
        if (choice) action(t.op, choice);
        else if (id) choose(id);
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  function panel(color: string) {
    const ours = c.side === color;
    const slots = (op: string) =>
      turns.map((a, i) => {
        if (a.op !== op || a.ours !== ours) return null;
        const x = h[i],
          champ = x && ch[x.id];
        const projected = projection?.teams[ours ? 0 : 1].find(
          (y) => y.id === x?.id,
        );
        const alternatives = projected?.options || [];
        const autoLabel = projected?.role
          ? "Auto " + projected.role + (alternatives.length > 1 ? " ↔" : "")
          : alternatives.length > 1
            ? "Flex"
            : "?";
        return (
          <div
            key={i}
            className={"slot " + (n === i ? "active" : "")}
            title={champ?.name}
          >
            {champ ? (
              <img
                src={"/icons/" + champ.icon}
                alt={champ.name}
                tabIndex={0}
                onFocus={() => m.H(x.id)}
                onMouseEnter={() => m.H(x.id)}
                onClick={() => m.D(x.id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") m.D(x.id);
                }}
              />
            ) : (
              <b>{a.pickLabel ?? String(i + 1).padStart(2, "0")}</b>
            )}
            {champ && a.pickLabel && <b className="pick-code">{a.pickLabel}</b>}
            {op === "pick" && (
              <>
                <strong>
                  {champ?.name || (i === n ? "En turno" : "Libre")}
                </strong>
                {x && (
                  <select
                    disabled={finished || busy}
                    aria-label={"Posición " + champ.name}
                    title={
                      x.role
                        ? "Manual · Elige Auto para desbloquear"
                        : alternatives
                            .map((r) => {
                              const e = projected?.evidence[r];
                              return (
                                r +
                                (e
                                  ? " · " +
                                    (e[0] ? "Pool · " : "") +
                                    e[1] +
                                    " SoloQ · " +
                                    e[2] +
                                    " competitivas"
                                  : "")
                              );
                            })
                            .join("\n") || "Sin evidencia suficiente"
                    }
                    value={x.role || ""}
                    onChange={(e) => action("role", x.id, e.target.value)}
                  >
                    <option value="">{x.role ? "Auto" : autoLabel}</option>
                    {roles.map((r) => (
                      <option
                        key={r}
                        value={r}
                        disabled={h.some(
                          (y) =>
                            y.ours === ours && y.id !== x.id && y.role === r,
                        )}
                      >
                        {x.role === r ? "🔒 " : ""}
                        {r}
                      </option>
                    ))}
                  </select>
                )}
              </>
            )}
          </div>
        );
      });
    return (
      <aside className={color}>
        <small>
          ● LADO {color.toUpperCase()}{" "}
          {turns.find((a) => a.op === "pick")?.ours === ours ? " / FP" : ""}
        </small>
        <h2>{ours ? s.name : "Rival"}</h2>
        <div className="bans">{slots("ban")}</div>
        <div className="picks">{slots("pick")}</div>
      </aside>
    );
  }
  return (
    <main>
      <header className="flex items-center gap-4">
        <h1>
          <i>◈</i> DraftIQ <em>NEXT</em>
        </h1>
        {!edit && (
          <>
            <button
              className={!meta ? "on" : ""}
              onClick={() => setMeta(false)}
            >
              Simulador
            </button>
            <button className={meta ? "on" : ""} onClick={() => setMeta(true)}>
              Meta
            </button>
          </>
        )}
        <button
          onClick={() => {
            E(edit ? null : structuredClone(s));
            Q("");
            C("");
            X("");
          }}
        >
          {edit ? "Cancelar" : "Equipo y pools"}
        </button>
        <button onClick={() => scouting(true)}>
          {edit ? "Ver historial" : "Scouting"}
        </button>
        {edit && player && (
          <button
            disabled={s.team[role].name !== player.name}
            onClick={() => showPool(true)}
          >
            Propuestas · {role}
          </button>
        )}
        {edit && player && reviewPool && (
          <PoolReview
            player={player}
            role={role}
            roles={roles.filter((r) => s.team[r].name === edit.team[r].name)}
            selectRole={R}
            rev={s.rev}
            ch={ch}
            change={change}
            close={() => showPool(false)}
          />
        )}
        {scout && (
          <History
            s={s}
            ch={ch}
            start={edit ? role : "TOP"}
            close={() => scouting(false)}
            manage={edit ? undefined : save}
            error={err}
          />
        )}
        {!edit && !meta && (
          <button
            className="seriesLaunch"
            aria-label="Series"
            disabled={busy}
            onClick={openManager}
          >
            {series
              ? "BO" +
                series.best +
                " · " +
                (finished ? "Final" : "G" + (series.games.length + 1)) +
                " · " +
                series.score.join("–") +
                (series.fearless ? " · Fearless " + blocked.size : "")
              : "Series"}
          </button>
        )}
        {seriesOpen && (
          <SeriesDialog
            s={s}
            ch={ch}
            busy={busy}
            error={err}
            send={trainingCommand}
            close={() => openSeries(false)}
            report={showArchive}
          />
        )}
        {archive && (
          <FinalReport
            ch={ch}
            ours={archive.side}
            report={archive.report as Report}
            historical={() => showArchive(undefined)}
          />
        )}
        <div className="dataSource">
          <span title={m.data?.version}>
            Oracle’s Elixir · Corte {m.data?.cutoff?.slice(0, 10) || "—"}
          </span>
          <span className="ml-auto" title={cat.sha256}>
            Riot Data Dragon · {cat.version}
          </span>
        </div>
        <small className="riotNotice">
          DraftIQ isn't endorsed by Riot Games and doesn't reflect the views or
          opinions of Riot Games or anyone officially involved in producing or
          managing Riot Games properties. Riot Games, and all associated
          properties are trademarks or registered trademarks of Riot Games, Inc.
        </small>
      </header>
      {!edit && <Filters m={m} meta={meta} />}
      {err && !seriesOpen && <div role="alert">{err}</div>}
      {meta && !edit ? (
        <>
          <button className="labLaunch" onClick={() => showLab(true)}>
            Laboratorio · comparar campeones
          </button>
          {lab && (
            <DraftLab
              ch={ch}
              patches={m.opts?.patches.map((p) => p.patch) ?? []}
              leagues={m.opts?.leagues ?? []}
              close={() => showLab(false)}
            />
          )}
          <MetaPage m={m} ch={ch} />
        </>
      ) : (
        <>
          {!edit && (
            <nav className="trainingNav flex items-center gap-4">
              <label>
                Mi lado{" "}
                <select
                  disabled={!!n || busy}
                  value={c.side}
                  onChange={(e) =>
                    save({ config: { ...c, side: e.target.value } })
                  }
                >
                  <option>Azul</option>
                  <option>Rojo</option>
                </select>
              </label>
              {(["confirmPick", "confirmBan"] as const).map((k) => (
                <label key={k}>
                  <input
                    type="checkbox"
                    disabled={busy || finished}
                    checked={c[k]}
                    onChange={() => save({ config: { ...c, [k]: !c[k] } })}
                  />{" "}
                  Confirmar {k === "confirmPick" ? "picks" : "bans"}
                </label>
              ))}
              <label>
                Rival{" "}
                <select
                  aria-label="Control del rival"
                  value={s.automatic ? "auto" : "manual"}
                  disabled={busy || finished}
                  onChange={(e) => trainingCommand({ op: e.target.value })}
                >
                  <option value="manual">Manual</option>
                  <option value="auto">Automático</option>
                </select>
              </label>
              {s.automatic && !finished && (
                <button
                  className="on"
                  disabled={busy}
                  onClick={() =>
                    trainingCommand({ op: s.paused ? "play" : "pause" })
                  }
                >
                  {s.paused ? "Reanudar" : "Pausar"}
                </button>
              )}
              {series && !t && !finished && (
                <button
                  className="primary"
                  disabled={busy}
                  onClick={openManager}
                >
                  Registrar resultado
                </button>
              )}
              <button
                className="ml-auto"
                disabled={!n || busy || finished}
                onClick={() => action("undo")}
              >
                ↶ Deshacer · Ctrl Z
              </button>
              <button
                disabled={!n || busy || finished}
                onClick={() =>
                  window.confirm("¿Vaciar el draft?") && action("reset")
                }
              >
                Reiniciar
              </button>
            </nav>
          )}
          {!edit && s.scope && (
            <small className="draftScope">
              Ámbito fijado de la partida ·{" "}
              {s.scope.patches.join(", ") || "Sin datos"} ·{" "}
              {s.scope.league || "Todas las ligas"} ·{" "}
              {s.scope.side === "Blue"
                ? "Azul"
                : s.scope.side === "Red"
                  ? "Rojo"
                  : "Ambos lados"}
              {s.scope.role ? " · " + s.scope.role : ""}
            </small>
          )}
          {!edit && autoTurn && (
            <div className="cpuWait">
              Rival automático · {t.op === "pick" ? "Selección" : "Ban"} · Meta
              público de Oracle’s Elixir{" "}
              <button onClick={openManager}>Ver decisiones</button>
            </div>
          )}
          {!edit && t && !autoTurn && (
            <Advice
              modeState={adviceMode}
              trainingState={training}
              s={s}
              ch={ch}
              query={m.query}
              inspectDraft={showContext}
              offer={offer}
              accept={choose}
              version={m.data?.version}
            />
          )}
          {!edit && !t && (
            <FinalReport report={projection} ch={ch} ours={c.side} />
          )}
          {!edit && t && contextId && (
            <DraftContext
              id={contextId}
              partner={contextPartner}
              ch={ch}
              rev={s.rev}
              league={scopeQuery.get("league")}
              training={training[0]}
              version={m.data?.version}
              window={relationWindow}
              changeWindow={changeWindow}
              close={() => inspectDraft("")}
            />
          )}
          <article className={edit ? "editing" : ""}>
            {edit && player ? (
              <aside>
                <small>PLANTILLA LOCAL</small>
                <input
                  aria-label="Equipo"
                  value={edit.name}
                  onChange={(e) => E({ ...edit, name: e.target.value })}
                />
                {roles.map((r) => (
                  <button
                    className={r === role ? "on" : ""}
                    key={r}
                    onClick={() => R(r)}
                  >
                    {r} · {edit.team[r].name}
                  </button>
                ))}
                <span>Sustituir · Para renombrar usa Scouting</span>
                <input
                  aria-label="Riot ID"
                  value={player.name}
                  title="Sustituir jugador. Para renombrar usa Scouting."
                  onChange={(e) => {
                    const name = e.target.value;
                    const original = s.team[role];
                    change(
                      name.toLowerCase() === original.name.toLowerCase()
                        ? { ...original, name }
                        : {
                            name,
                            pool: {},
                            status: "PENDING",
                            confirmed: [],
                            suggestions: {},
                            use_suggestions: false,
                          },
                    );
                  }}
                />
                <select
                  value={player.status}
                  onChange={(e) => change({ status: e.target.value })}
                >
                  <option value="PENDING">Pendiente</option>
                  <option value="DRAFT">Provisional</option>
                  <option value="CONFIRMED">Confirmado</option>
                </select>
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => save({ team: edit.team, name: edit.name })}
                >
                  Guardar equipo
                </button>
              </aside>
            ) : (
              panel("Azul")
            )}
            <section>
              {player ? (
                <>
                  <div className="flex gap-1">
                    {Object.entries(grades).map(([g, label]) => (
                      <button
                        className={grade === g ? "on" : ""}
                        key={g}
                        onClick={() => G(g)}
                      >
                        {g} · {label}
                      </button>
                    ))}
                  </div>
                  <span>
                    Elige categoría y campeón. Repite para quitarlo del pool.
                    Sin marca = sin clasificar.
                  </span>
                </>
              ) : (
                <h2 className={t ? side(t.ours) : ""}>
                  {t ? (
                    <>
                      {t.pickLabel ? (
                        <>PICK {t.pickLabel}</>
                      ) : (
                        <>
                          <small>{n + 1} / 20</small>　BAN {t.phase}
                        </>
                      )}
                      　·　{side(t.ours)} / {t.ours ? "Nosotros" : "Rival"}
                    </>
                  ) : (
                    "✓ Draft completo"
                  )}
                </h2>
              )}
              <div className="flex gap-2">
                <input
                  ref={input}
                  type="search"
                  placeholder="Buscar campeón   /"
                  value={query}
                  onChange={(e) => {
                    Q(e.target.value);
                    C("");
                  }}
                />
                {!edit && (
                  <select
                    aria-label="Orden del catálogo"
                    value={m.order}
                    onChange={(e) => m.S(e.target.value as typeof m.order)}
                  >
                    <option value="name">Nombre</option>
                    <option value="presence">Presencia</option>
                    <option value="pick_rate">Pick rate</option>
                    <option value="ban_rate">Ban rate</option>
                  </select>
                )}
                {!edit && (
                  <select
                    value={filter}
                    onChange={(e) => {
                      F(e.target.value);
                      C("");
                    }}
                  >
                    <option value="">Todos los pools</option>
                    {roles.map((r) => (
                      <option key={r}>{r}</option>
                    ))}
                  </select>
                )}
              </div>
              <div className="champions" key={query + filter}>
                {ids.map((id) => {
                  const g = (player || s.team[filter])?.pool[id];
                  const proposed = player?.suggestions?.[role]?.[id];
                  return (
                    <div
                      key={id}
                      className="tileBox"
                      onMouseEnter={() => {
                        if (!edit) m.H(id);
                      }}
                      onMouseLeave={() => m.H("")}
                    >
                      <button
                        onFocus={() => {
                          if (!edit) m.H(id);
                        }}
                        onBlur={() => m.H("")}
                        className={
                          "tile " +
                          (choice === id ? "on" : "") +
                          (!edit && blocked.has(id) ? " lockedPick" : "")
                        }
                        title={
                          ch[id].name +
                          (!edit && blocked.has(id)
                            ? " · Bloqueado por Fearless"
                            : "") +
                          (g ? " · " + grades[g] : "")
                        }
                        disabled={busy || (!edit && (!t || !available(id)))}
                        onClick={() => {
                          choose(id);
                          if (!edit) input.current?.focus();
                        }}
                      >
                        <img src={"/icons/" + ch[id].icon} alt="" />
                        {!edit && blocked.has(id) ? (
                          <b>Fearless</b>
                        ) : g ? (
                          <b>{g}</b>
                        ) : proposed && proposed !== "dismiss" ? (
                          <b title="Provisional">~{proposed}</b>
                        ) : null}
                        {ch[id].name}
                      </button>
                      {!edit && (
                        <button
                          className="inspect"
                          aria-label={"Consultar " + ch[id].name}
                          onClick={() => m.D(id)}
                        >
                          i
                        </button>
                      )}
                      {!edit && t && (
                        <button
                          className="inspect contextInspect"
                          type="button"
                          aria-label={"Evidencia de " + ch[id].name}
                          onClick={() => showContext(id)}
                        >
                          ≡
                        </button>
                      )}
                    </div>
                  );
                })}
                {!ids.length && <span>Sin resultados</span>}
              </div>
              {!edit && <Preview m={m} ch={ch} id={m.hover || choice} />}
              {!edit && t && (
                <button
                  className="primary"
                  disabled={!choice || busy || autoTurn}
                  onClick={() => action(t.op, choice)}
                >
                  {autoTurn
                    ? "Turno automático"
                    : choice
                      ? "Confirmar " + t.op + " · " + ch[choice].name + " ↵"
                      : confirm
                        ? "Selecciona un campeón"
                        : "Selección inmediata"}
                </button>
              )}
            </section>
            {!edit && panel("Rojo")}
          </article>
          {!edit && (
            <footer>
              {turns.map((a, i) => (
                <div
                  key={i}
                  className={side(a.ours) + (i === n ? " active" : "")}
                  title={
                    (a.pickLabel ?? "BAN " + (i + 1)) +
                    (h[i] ? " · " + ch[h[i].id].name : "")
                  }
                >
                  {h[i] ? (
                    <img
                      alt={ch[h[i].id].name}
                      src={"/icons/" + ch[h[i].id].icon}
                    />
                  ) : (
                    (a.pickLabel ?? "BAN " + (i + 1))
                  )}
                  {h[i] && a.pickLabel && (
                    <b className="pick-code">{a.pickLabel}</b>
                  )}
                </div>
              ))}
            </footer>
          )}
        </>
      )}
      <div className="footnote">
        {!meta && !edit && (s.automatic || series || lastDecision) ? (
          <>
            <button className="trainingEvidence" onClick={openManager}>
              {s.pause_reason ||
                (lastDecision
                  ? "Rival · " +
                    ch[lastDecision.id].name +
                    " · " +
                    lastDecision.reason +
                    " · " +
                    lastDecision.evidence
                  : "Series · Historial y pools")}
            </button>
            {scarce.length > 0 && (
              <button className="scarcity" onClick={openManager}>
                ⚠ Pool ≤1 · {scarce.join(" / ")}
              </button>
            )}
          </>
        ) : (
          <>
            <span>
              {meta && !edit
                ? "Conteos históricos de Oracle’s Elixir · Tim Sevenhuysen"
                : "Estándar provisional · Sin validar para torneos bolivianos"}
            </span>
            <span>Alternativas informativas · Selección manual</span>
          </>
        )}
        <button onClick={() => L(true)}>Aviso Riot Games</button>
      </div>
      <dialog ref={dialog} onClose={() => m.D("")}>
        <button onClick={() => m.D("")}>Cerrar ×</button>
        {m.dialog && (
          <>
            <History
              s={s}
              ch={ch}
              champion={m.dialog}
              pick={h.find((a) => a.op === "pick" && a.id === m.dialog)}
            />
            <Profile
              draft={h.filter((a) => a.op === "pick")}
              id={m.dialog}
              ch={ch}
              m={m}
            />
          </>
        )}
      </dialog>
      {legal && (
        <dialog open>
          <button onClick={() => L(false)}>Cerrar</button>
          <p>
            DraftIQ-Next isn't endorsed by Riot Games and doesn't reflect the
            views or opinions of Riot Games or anyone officially involved in
            producing or managing Riot Games properties. Riot Games, and all
            associated properties are trademarks or registered trademarks of
            Riot Games, Inc.
          </p>
        </dialog>
      )}
    </main>
  );
}
const el = document.getElementById("root")!;
Promise.all([api("state"), api("catalog")])
  .then(([initial, cat]) =>
    createRoot(el).render(<App initial={initial} cat={cat} />),
  )
  .catch((e) => (el.textContent = String(e)));
