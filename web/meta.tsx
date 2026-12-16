import { useEffect, useState, useRef } from "react";
import "./meta.css";
type Rate = number | null;
type Metrics = {
  picks: number;
  bans: number;
  pick_rate: Rate;
  ban_rate: Rate;
  presence_count: number;
  presence: Rate;
  wins: number;
  losses: number;
  results: number;
  win_rate: Rate;
};
type Row = Metrics & {
  name: string;
  roles: Record<string, number>;
  role_sample: number;
  role_rates: Record<string, Rate>;
  sides: { Blue: Metrics; Red: Metrics };
};
type Catalog = Record<string, { name: string; icon: string }>;
type Meta = {
  version: string;
  cutoff: string | null;
  last_game: string | null;
  filters: { patches: string[] };
  warnings: string[];
  leagues: Record<string, number>;
  patch_counts: Record<string, number>;
  rows: Record<string, Row>;
  n: {
    games: number;
    picks: number;
    bans: number;
    presence: number;
    role_games: number;
  };
};
type Options = {
  patches: { patch: string; games: number }[];
  leagues: string[];
  target: string | null;
  updated: string | null;
  cutoff: string | null;
};
const url = "/api/competitive/";
const clean = {
  patches: [] as string[],
  target: false,
  league: "",
  role: "",
  side: "",
};
const pct = (v: Rate) =>
  v == null ? "—" : v.toFixed(1).replace(".", ",") + " %";
const count = (n: number, d: number) => (d ? n : "—");
const roles = ["TOP", "JG", "MID", "ADC", "SUP"];
const labels = {
  name: "Campeón",
  picks: "Picks",
  pick_rate: "Pick %",
  bans: "Bans",
  ban_rate: "Ban %",
  presence: "Presencia",
  wins: "V",
  losses: "D",
  results: "Muestra",
  win_rate: "WR %",
};
type Key = keyof typeof labels;
const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, "");
async function get<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url + path, init);
  const body = await r.json();
  if (!r.ok)
    throw Error(
      typeof body.detail === "string"
        ? body.detail
        : "No se pudieron obtener los datos",
    );
  return body;
}
export function useMeta() {
  const [filters, setFilters] = useState(clean),
    [opts, O] = useState<Options>(),
    [rev, V] = useState(0);
  const [result, Z] = useState<{ key: string; data?: Meta; error?: boolean }>();
  const [message, M] = useState(""),
    [uploading, U] = useState(false),
    [dialog, D] = useState(""),
    [hover, H] = useState("");
  const [order, S] = useState<Key>("name");
  const params = new URLSearchParams();
  for (const k of ["side", "league", "role"] as const)
    if (filters[k]) params.set(k, filters[k]);
  if (filters.target) params.set("target", "true");
  for (const p of filters.patches) params.append("patch", p);
  const query = params.toString(),
    key = rev + "?" + query;
  useEffect(() => {
    const c = new AbortController();
    get<Options>("filters", { signal: c.signal })
      .then((o) => {
        if (!c.signal.aborted) O(o);
      })
      .catch(() => {
        if (!c.signal.aborted) O(undefined);
      });
    return () => c.abort();
  }, [rev]);
  useEffect(() => {
    const c = new AbortController();
    const timeout = setTimeout(
      () =>
        get<Meta>("meta?" + query, { signal: c.signal })
          .then((data) => {
            if (!c.signal.aborted) Z({ key, data });
          })
          .catch(() => {
            if (!c.signal.aborted) Z({ key, error: true });
          }),
      45,
    );
    return () => {
      clearTimeout(timeout);
      c.abort();
    };
  }, [key, query]);
  const data = result?.key === key ? result.data : undefined;
  const failed = result?.key === key && result.error;
  function update(f: Partial<typeof clean>) {
    setFilters((v) => ({ ...v, ...f }));
    H("");
  }
  function refresh() {
    V((v) => v + 1);
  }
  async function write(patch: string | null, file?: File) {
    if (uploading) return;
    const year = file?.name.match(/^(20\d\d).*\.csv$/i)?.[1];
    if (file && !year) {
      M("El nombre debe comenzar por el año y terminar en .csv");
      return;
    }
    if (
      file &&
      !window.confirm(
        "¿Importar " + file.name + " en la base competitiva local?",
      )
    )
      return;
    U(true);
    M(file ? "Validando e importando…" : "Guardando…");
    try {
      const r = await get<{
        changed: number;
        seen: string | number;
        cutoff: string;
      }>(file ? "import?year=" + year : "target-patch", {
        method: file ? "POST" : "PUT",
        headers: {
          "Content-Type": file ? "text/csv" : "application/json",
          "X-DraftIQ": "local",
        },
        body: file || JSON.stringify({ patch }),
      });
      M(
        file
          ? (r.seen === "unchanged"
              ? "Archivo sin cambios"
              : r.changed + " partidas actualizadas de " + r.seen) +
              " · Corte " +
              r.cutoff.slice(0, 10)
          : "Objetivo guardado",
      );
      if (!file) update({ target: !!patch, patches: [] });
      refresh();
    } catch (e) {
      M(String(e));
    } finally {
      U(false);
    }
  }
  return {
    query,
    data,
    filters,
    update,
    opts,
    failed,
    message,
    uploading,
    write,
    refresh,
    dialog,
    D,
    hover,
    H,
    order,
    S,
  };
}
type Model = ReturnType<typeof useMeta>;
export function compare(
  a: string,
  b: string,
  ch: Catalog,
  data: Meta | undefined,
  k: Key,
  desc = true,
) {
  const byName = ch[a].name.localeCompare(ch[b].name);
  if (k === "name") return byName * (desc ? -1 : 1);
  const x = data?.rows[a]?.[k],
    y = data?.rows[b]?.[k];
  if (x == null || y == null)
    return Number(x == null) - Number(y == null) || byName;
  return (x - y) * (desc ? -1 : 1) || byName;
}
export function Filters({ m, meta }: { m: Model; meta: boolean }) {
  const { data: d, opts, filters: f, update: u } = m;
  const pop = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const close = (e: Event) => {
      if (pop.current && !pop.current.contains(e.target as Node))
        pop.current.open = false;
    };
    document.addEventListener("pointerdown", close);
    document.addEventListener("focusin", close);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("focusin", close);
    };
  }, []);
  const title = f.target
    ? "Objetivo " + (opts?.target || "")
    : f.patches.length
      ? f.patches.join(" + ")
      : "Último · " + (opts?.patches[0]?.patch || "—");
  const leagues = Object.keys(d?.leagues || {});
  return (
    <div className="metaFilters">
      <details
        ref={pop}

        onKeyDown={(e) => {
          if (e.key === "Escape") e.currentTarget.open = false;
        }}
      >
        <summary title={title}>{title} ▾</summary>
        <div className="patchMenu">
          <button onClick={() => u({ target: false, patches: [] })}>
            Último disponible
          </button>
          {opts?.target && (
            <button onClick={() => u({ target: true, patches: [] })}>
              Objetivo {opts.target}
            </button>
          )}
          <small>SELECCIÓN MÚLTIPLE</small>
          {opts?.patches.map(({ patch, games }) => (
            <label key={patch}>
              <input
                type="checkbox"
                checked={f.patches.includes(patch)}
                onChange={(e) =>
                  u({
                    target: false,
                    patches: e.target.checked
                      ? [...f.patches, patch]
                      : f.patches.filter((v) => v !== patch),
                  })
                }
              />{" "}
              {patch}
              <span>{games}</span>
            </label>
          ))}
        </div>
      </details>
      <select
        aria-label="Liga"
        value={f.league}
        onChange={(e) => u({ league: e.target.value })}
      >
        <option value="">Todas las ligas</option>
        {opts?.leagues.map((l) => (
          <option key={l}>{l}</option>
        ))}
      </select>
      <select
        aria-label="Posición histórica"
        value={f.role}
        onChange={(e) => u({ role: e.target.value })}
      >
        <option value="">Todas las posiciones</option>
        {roles.map((r) => (
          <option key={r}>{r}</option>
        ))}
      </select>
      <select
        aria-label="Lado histórico"
        value={f.side}
        onChange={(e) => u({ side: e.target.value })}
      >
        <option value="">Ambos lados</option>
        <option value="Blue">Azul</option>
        <option value="Red">Rojo</option>
      </select>
      <button
        title="Restablecer filtros"
        aria-label="Restablecer filtros"
        onClick={() => u(clean)}
      >
        ↺
      </button>
      {m.failed ? (
        <button onClick={m.refresh}>Datos no disponibles · Reintentar</button>
      ) : !d ? (
        <span>Cargando meta…</span>
      ) : (
        <div
          className="notice"
          title={Object.entries(d.leagues)
            .map(([l, n]) => l + " " + n)
            .join(" · ")}
        >
          {!d.n.games
            ? "Sin partidas para estos filtros"
            : d.n.games +
              " partidas · " +
              (leagues.length === 1
                ? "Solo " + leagues[0]
                : leagues.length + " ligas")}
          {d.warnings.includes("MISSING_PATCH") ? " · Falta cobertura" : ""}
          {d.warnings.includes("EXCLUSIONS") ? " · Con exclusiones" : ""}
        </div>
      )}
      {!meta && f.role && (
        <strong className="roleHint">
          Bans y presencia sin filtro de posición
        </strong>
      )}
    </div>
  );
}
function Metric({
  percentage,
  label,
  value,
  n,
}: {
  label: string;
  percentage: Rate;
  value: number;
  n: number;
}) {
  return (
    <div className="metric">
      <span>{label}</span>
      <strong>{pct(percentage)}</strong>
      <span>{n ? value + " / " + n : "Sin datos"}</span>
    </div>
  );
}

type PickInfo = { id: string; role: string | null; ours: boolean };
type CardProps = { id: string; m: Model; ch: Catalog; draft?: PickInfo[] };
type Base = { n: number; wr: number };
const kinds = { direct: "Directo", indirect: "Indirecto", synergy: "Sinergia" };
type Pair = {
  role: string;
  other: number;
  other_role: string;
  type: keyof typeof kinds;
  botlane: boolean;
  n: number;
  wins: number;
  losses: number;
  wr: number;
  base_a: Base;
  base_b: Base;
  delta_a: number;
  delta_b: number;
};
type Report = {
  rows: Pair[];
  eligible: number;
  source: string;
  cutoff: string;
  version: string;
  filters: { patches: string[] };
};
const pp = (v: number) =>
  v.toLocaleString("es", {
    signDisplay: "exceptZero",
    maximumFractionDigits: 1,
  }) + " pp";

function Relations({ id, m, ch, draft }: CardProps) {
  const focus = draft?.find((a) => a.id === id);
  const others = draft?.filter((a) => a.id !== id) ?? [];
  const [mode, setMode] = useState(others.length ? "draft" : "all");
  const [order, sort] = useState<"n" | "wr" | "delta_a" | "delta_b">("n");
  const [report, set] = useState<Report | null>();
  const path = "relationships?champion=" + id + "&" + m.query;
  useEffect(() => {
    const c = new AbortController();
    get<Report>(path, { signal: c.signal })
      .then((d) => {
        if (!c.signal.aborted) set(d);
      })
      .catch(() => {
        if (!c.signal.aborted) set(null);
      });
    return () => c.abort();
  }, [path]);
  if (report === null) return <p>Relaciones no disponibles</p>;
  if (!report) return <p>Consultando relaciones…</p>;
  if (report.version !== m.data?.version)
    return <p>La fuente cambió. Actualiza Meta.</p>;
  const ally = (a: PickInfo) => a.ours === (focus?.ours ?? true);
  const rows = report.rows
    .filter((r) => {
      if (mode === "draft")
        return (
          (!focus?.role || focus.role === r.role) &&
          others.some(
            (a) =>
              a.id === String(r.other) &&
              ally(a) === (r.type === "synergy") &&
              (!a.role || a.role === r.other_role),
          )
        );
      return (
        mode === "all" || mode === r.type || (mode === "botlane" && r.botlane)
      );
    })
    .sort((a, b) => b[order] - a[order]);
  const missing = others.filter(
    (a) => !rows.some((r) => String(r.other) === a.id),
  );
  return (
    <section className="pairs">
      <div className="pairControls">
        <select
          aria-label="Relación"
          value={mode}
          onChange={(e) => setMode(e.target.value)}
        >
          {draft && <option value="draft">Draft actual</option>}
          <option value="all">Todas</option>
          <option value="direct">Directos</option>
          <option value="indirect">Indirectos</option>
          <option value="synergy">Sinergias</option>
          <option value="botlane">Botlane</option>
        </select>
        <select
          aria-label="Orden de relaciones"
          value={order}
          onChange={(e) => sort(e.target.value as typeof order)}
        >
          <option value="n">Muestra ↓</option>
          <option value="wr">WR ↓</option>
          <option value="delta_a">Δ A ↓</option>
          <option value="delta_b">Δ B ↓</option>
        </select>
      </div>
      <small>
        {report.filters.patches.join(", ")} ·{" "}
        {m.filters.league || "Todas las ligas"} · {report.eligible} partidas
        elegibles
        <br />
        {report.source} · Corte {report.cutoff?.slice(0, 10)}
      </small>
      <p>
        W/L y WR desde A ({ch[id].name}). Cada Δ compara el WR de ese campeón
        con su base del mismo rol y lado histórico. Asociación descriptiva, sin
        inferencia causal.
      </p>
      {mode === "draft" && (
        <>
          <p>
            {focus
              ? focus.ours
                ? "Equipo propio"
                : "Equipo rival"
              : "Consulta como aliado"}{" "}
            · {focus?.role || "Por rol histórico"} · Roles sin asignar
            desglosados
          </p>
          {!others.length && <p>Sin otros picks en el draft.</p>}
          {missing.map((a) => (
            <p key={a.id}>
              {ally(a) ? "Aliado" : "Rival"} · {ch[a.id].name} {a.role} · N 0 ·
              Sin datos
            </p>
          ))}
        </>
      )}
      {!rows.length && <p>Sin observaciones para estos filtros.</p>}
      {rows.map((r) => (
        <article key={[r.role, r.other, r.other_role, r.type].join("-")}>
          <header>
            <img
              width="30"
              height="30"
              src={"/icons/" + ch[r.other]?.icon}
              alt=""
            />
            <div>
              <b>
                {ch[r.other]?.name ?? r.other} · {r.other_role}
              </b>
              <br />
              {r.type === "synergy" ? "Aliado" : "Rival"} ·{" "}
              {r.botlane ? "Sinergia · Botlane" : kinds[r.type]}
            </div>
          </header>
          <strong>
            N {r.n} · W/L {r.wins}/{r.losses} · WR {pct(r.wr)}
          </strong>
          <div>
            A {r.role} · {pct(r.base_a.wr)} (N {r.base_a.n}) · Δ {pp(r.delta_a)}
          </div>
          <div>
            B {r.other_role} · {pct(r.base_b.wr)} (N {r.base_b.n}) · Δ{" "}
            {pp(r.delta_b)}
          </div>
        </article>
      ))}
    </section>
  );
}

export function Profile({ id, m, ch, draft }: CardProps) {
  const [pairs, toggle] = useState(false);
  const d = m.data,
    x = d?.rows[id];
  if (!d || !x) return <div>Sin datos competitivos</div>;
  const nr = x.role_sample;
  return (
    <aside className="profile">
      <div className="identity">
        <img src={"/icons/" + ch[id].icon} alt="" />
        <div>
          <small>FICHA HISTÓRICA</small>
          <h2>{ch[id].name}</h2>
          <span>
            {d.n.games} partidas ·{" "}
            {m.filters.side === "Blue"
              ? "Azul"
              : m.filters.side === "Red"
                ? "Rojo"
                : "Ambos lados"}{" "}
            · {m.filters.role || "Todas las posiciones"}
          </span>
        </div>
      </div>
      <button aria-pressed={pairs} onClick={() => toggle(!pairs)}>
        {pairs ? "Volver a resumen" : "Counters y sinergias"}
      </button>
      {pairs ? (
        <Relations key={id + m.query} id={id} m={m} ch={ch} draft={draft} />
      ) : (
        <>
          <div className="metrics">
            <Metric
              percentage={x.presence}
              label="Presencia"
              value={x.presence_count}
              n={d.n.presence}
            />
            <Metric
              percentage={x.win_rate}
              label="Win rate"
              value={x.wins}
              n={x.results}
            />
            <Metric
              percentage={x.pick_rate}
              label="Pick rate"
              value={x.picks}
              n={d.n.picks}
            />
            <Metric
              percentage={x.ban_rate}
              label="Ban rate"
              value={x.bans}
              n={d.n.bans}
            />
          </div>
          <span>
            {x.results
              ? x.wins + " victorias · " + x.losses + " derrotas"
              : "Sin resultados válidos"}{" "}
            · {x.picks - x.results} picks sin resultado
          </span>
          {m.filters.role && (
            <div className="notice">
              Bans y presencia sin filtro de posición
            </div>
          )}
          <small>POSICIONES · {nr} PICKS CON ROL</small>
          <div className="roleList">
            {roles.map((r) => (
              <div key={r}>
                {r}
                <progress value={x.roles[r]} max={nr || 1} />
                <span>{nr ? x.roles[r] + " / " + nr : "—"}</span>
                {pct(x.role_rates[r])}
              </div>
            ))}
          </div>
          <small>COMPARATIVA POR LADO</small>
          <div className="breakdown">
            <span>Lado</span>
            <span>Picks</span>
            <span>Bans</span>
            <span>V / D</span>
            <span>WR</span>
            {(["Blue", "Red"] as const).map((s) => {
              const v = x.sides[s];
              return (
                <div key={s} className={s === "Blue" ? "Azul" : "Rojo"}>
                  <b>{s === "Blue" ? "Azul" : "Rojo"}</b>
                  <span>{count(v.picks, d.n.picks)}</span>
                  <span>{count(v.bans, d.n.bans)}</span>
                  <span>{v.results ? v.wins + " / " + v.losses : "—"}</span>
                  <span>{pct(v.win_rate)}</span>
                </div>
              );
            })}
          </div>
          <span>
            Oracle’s Elixir · Corte {d.cutoff?.slice(0, 10)} · Última del filtro{" "}
            {d.last_game?.slice(0, 10) || "—"}
          </span>
        </>
      )}
    </aside>
  );
}
export function Preview({ m, ch, id }: { m: Model; ch: Catalog; id: string }) {
  const x = m.data?.rows[id];
  return (
    <button className="preview" disabled={!x} onClick={() => m.D(id)}>
      {x ? (
        <>
          <strong>{ch[id].name}</strong>
          <span>Pick {pct(x.pick_rate)}</span>
          <span>Ban {pct(x.ban_rate)}</span>
          <span>Pres. {pct(x.presence)}</span>
          <span>
            WR {pct(x.win_rate)} · n={x.results}
          </span>
          <b>ⓘ</b>
        </>
      ) : m.failed ? (
        "Estadísticas no disponibles"
      ) : (
        "Histórico · Pasa el cursor o pulsa ⓘ para consultar sin seleccionar"
      )}
    </button>
  );
}
function ImportPanel({ m }: { m: Model }) {
  const [patch, P] = useState(m.opts?.target || "");
  return (
    <div className="tools">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          m.write(patch.trim() || null);
        }}
      >
        <label>
          Objetivo{" "}
          <input
            aria-label="Parche objetivo"
            placeholder="16.23"
            value={patch}
            onChange={(e) => P(e.target.value)}
          />
        </label>
        <button disabled={m.uploading}>Guardar</button>
      </form>
      <label className="file">
        Importar CSV local
        <input
          disabled={m.uploading}
          type="file"
          accept=".csv"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) m.write(null, file);
            e.target.value = "";
          }}
        />
      </label>
      <span role="status">
        {m.message || "Última carga " + (m.opts?.updated?.slice(0, 10) || "—")}
      </span>
    </div>
  );
}
export function MetaPage({ m, ch }: { m: Model; ch: Catalog }) {
  const [query, Q] = useState(""),
    [key, K] = useState<Key>("presence"),
    [desc, T] = useState(true),
    [active, A] = useState("");
  const d = m.data;
  const ids = Object.keys(ch)
    .filter(
      (id) =>
        d?.rows[id] &&
        norm(ch[id].name).includes(norm(query)) &&
        (!m.filters.role || d.rows[id].picks > 0),
    )
    .sort((a, b) => compare(a, b, ch, d, key, desc));
  const selected = ids.includes(active) ? active : ids[0];
  return (
    <>
      <div className="metaIntro">
        <h2>Meta competitivo</h2>
        <ImportPanel m={m} />
      </div>
      {d && (
        <div className="samples">
          {(
            [
              ["games", "Partidas"],
              ["picks", "Elegibles · Picks"],
              ["bans", "Elegibles · Bans"],
              ["presence", "Base común · Presencia"],
            ] as const
          ).map(([k, l]) => (
            <div key={k}>
              <span>{l}</span>
              <strong>{d.n[k]}</strong>
              <span>
                {k === "games"
                  ? "Ventana actual"
                  : d.n.games - d.n[k] + " excluidas"}
              </span>
            </div>
          ))}
        </div>
      )}
      <div className="metaBody">
        <div className="sheet">
          <div className="tableTop">
            <input
              type="search"
              placeholder="Buscar en el meta"
              value={query}
              onChange={(e) => {
                Q(e.target.value);
              }}
            />
            <span>
              {m.filters.role
                ? "Picks en " +
                  m.filters.role +
                  " · Bans y presencia sin filtro de posición"
                : "Por partida · V y D solo con ganador confirmado"}
            </span>
          </div>
          <div
            className="tableScroll"
            key={key + desc + query + JSON.stringify(m.filters)}
          >
            <table>
              <thead>
                <tr>
                  {(Object.keys(labels) as Key[]).map((k) => (
                    <th
                      key={k}
                      aria-sort={
                        key === k ? (desc ? "descending" : "ascending") : "none"
                      }
                    >
                      <button
                        onClick={() => {
                          K(k);
                          T(key === k ? !desc : k !== "name");
                        }}
                      >
                        {labels[k]} {key === k ? (desc ? "↓" : "↑") : ""}
                      </button>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {d &&
                  d.n.games > 0 &&
                  ids.map((id) => {
                    const x = d.rows[id];
                    const hint =
                      "Picks " +
                      x.picks +
                      "/" +
                      d.n.picks +
                      " · Bans " +
                      x.bans +
                      "/" +
                      d.n.bans +
                      " · Presencia " +
                      x.presence_count +
                      "/" +
                      d.n.presence +
                      " · WR " +
                      x.wins +
                      "/" +
                      x.results;
                    return (
                      <tr
                        key={id}
                        title={hint}
                        className={selected === id ? "selected" : ""}
                        onClick={() => A(id)}
                      >
                        <td>
                          <button
                            onFocus={() => A(id)}
                            aria-label={ch[id].name + " · " + hint}
                          >
                            <img src={"/icons/" + ch[id].icon} alt="" />
                            {ch[id].name}
                          </button>
                        </td>
                        <td>{count(x.picks, d.n.picks)}</td>
                        <td>{pct(x.pick_rate)}</td>
                        <td>{count(x.bans, d.n.bans)}</td>
                        <td>{pct(x.ban_rate)}</td>
                        <td className="bar">
                          {pct(x.presence)}
                          <i style={{ width: (x.presence || 0) + "%" }} />
                        </td>
                        <td>{count(x.wins, x.results)}</td>
                        <td>{count(x.losses, x.results)}</td>
                        <td>{x.results}</td>
                        <td>{pct(x.win_rate)}</td>
                      </tr>
                    );
                  })}
              </tbody>
            </table>
            {(!ids.length || !d?.n.games) && (
              <p>
                {m.failed
                  ? "La base competitiva no está disponible"
                  : !d
                    ? "Cargando…"
                    : !d.n.games
                      ? "Sin partidas. Cambia los filtros para consultar otra ventana."
                      : "Sin campeones para esta búsqueda o posición."}
              </p>
            )}
          </div>
        </div>
        {selected && d?.n.games ? (
          <Profile id={selected} m={m} ch={ch} />
        ) : (
          <aside>Sin datos para la ficha</aside>
        )}
      </div>
    </>
  );
}
