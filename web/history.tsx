import { useState, useEffect, useRef } from "react";
import type { State, Catalog } from "./app";
import { LiveScouting } from "./liveScouting";
type Row = {
  id: string;
  role: string;
  n: number;
  wins: number;
  wr: number;
  last: number;
  activity: number[];
};
type Result = {
  available: boolean;
  rows: Row[];
  patches: string[];
  cutoff: number | null;
  now: number;
};
type Props = {
  s: State;
  ch: Catalog["champions"];
  start?: string;
  champion?: string;
  pick?: State["history"][number];
  close?: () => void;
  manage?: (data: object) => Promise<void>;
  error?: string;
};
function date(t: number) {
  return new Date(t).toLocaleDateString("es-BO", {
    timeZone: "America/La_Paz",
  });
}
export function History({
  s,
  ch,
  start,
  champion,
  pick,
  close,
  manage,
  error,
}: Props) {
  const modal = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    modal.current?.showModal();
  }, []);
  const [side, S] = useState<"team" | "rival">(
    pick?.ours === false ? "rival" : "team",
  );
  const [slot, T] = useState(start || pick?.role || "");
  const [role, R] = useState(slot);
  const [queue, Q] = useState(420),
    [days, D] = useState(90),
    [patch, P] = useState("");
  const [name, N] = useState(""),
    [search, F] = useState(""),
    [order, O] = useState("n");
  const legacy = !s.rival || !s.bench?.team || !s.bench?.rival;
  const player = s[side]?.[slot],
    roles = Object.keys(s.team);
  const [epoch, bump] = useState(0);
  const [report, Z] = useState<{ key: string; data?: Result }>();
  const key = JSON.stringify({
    rev: s.rev,
    side,
    slot,
    role: role || null,
    queue,
    days,
    patch,
  });
  useEffect(() => {
    if (legacy || !slot || !player) return;
    const c = new AbortController();
    fetch("/api/personal", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: key,
      signal: c.signal,
    })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((data) => {
        if (!c.signal.aborted) Z({ key, data });
      })
      .catch(() => {
        if (!c.signal.aborted) Z({ key });
      });
    return () => c.abort();
  }, [key, player, slot, legacy, epoch]);
  if (legacy) {
    const notice = (
      <p role="alert">
        Scouting requiere actualizar el servidor. Reinicia DraftIQ-Next y
        recarga esta página.
      </p>
    );
    return champion ? (
      notice
    ) : (
      <dialog className="scout" ref={modal} onClose={close}>
        <button onClick={close}>Cerrar</button>
        {notice}
      </dialog>
    );
  }
  const data = report?.key === key ? report.data : undefined;
  const rows = (data?.rows || [])
    .filter(
      (x) =>
        (!champion || x.id === champion) &&
        (ch[x.id]?.name || x.id).toLowerCase().includes(search.toLowerCase()),
    )
    .sort((a, b) =>
      order === "name"
        ? (ch[a.id]?.name || a.id).localeCompare(ch[b.id]?.name || b.id)
        : order === "wr"
          ? b.wr - a.wr
          : order === "last"
            ? b.last - a.last
            : b.n - a.n,
    );
  function select(r: string) {
    T(r);
    R(r);
    N("");
    P("");
    F("");
  }
  function submit(rename: boolean) {
    manage?.({ manage: { side, role: slot, name, rename } });
  }
  const body = (
    <div className="hist">
      <div className="hbar">
        <select
          aria-label="Plantilla"
          value={side}
          onChange={(e) => {
            S(e.target.value === "team" ? "team" : "rival");
            select(slot);
          }}
        >
          <option value="team">Propio</option>
          <option value="rival">Rival</option>
        </select>
        <select
          aria-label="Jugador"
          value={slot}
          onChange={(e) => select(e.target.value)}
        >
          <option value="">Elegir jugador</option>
          {roles.map((r) => (
            <option key={r} value={r}>
              {r} · {s[side][r]?.name || "Libre"}
            </option>
          ))}
        </select>
      </div>
      {manage && slot && (
        <>
          <div className="hbar">
            <input
              aria-label="Riot ID de scouting"
              placeholder="Nombre#tag"
              list="reserves"
              value={name}
              onChange={(e) => N(e.target.value)}
            />
            <datalist id="reserves">
              {Object.values(s.bench[side]).map((p) => (
                <option key={p.name}>{p.name}</option>
              ))}
            </datalist>
            <button disabled={!name} onClick={() => submit(false)}>
              Asignar o intercambiar
            </button>
            <button
              disabled={!name || !player}
              onClick={() => {
                if (
                  confirm(
                    "¿Es la misma cuenta? Conservará su historial y pool.",
                  )
                )
                  submit(true);
              }}
            >
              Renombrar
            </button>
          </div>
          <span>
            Usa un Riot ID activo para intercambiar posiciones. Los sustituidos
            quedan en reserva.
          </span>
          {error && <p role="alert">{error}</p>}
        </>
      )}
      {manage && !champion && (
        <LiveScouting
          s={s}
          ch={ch}
          player={player?.name}
          refresh={() => bump((n) => n + 1)}
          activate={(name) => manage({ scouting_roster: name })}
        />
      )}
      {manage && side === "rival" && !!rows.length && (
        <p>
          Posibles target bans según el filtro ·{" "}
          {[...rows]
            .sort((a, b) => b.n - a.n)
            .slice(0, 3)
            .map(
              (r) =>
                (ch[r.id]?.name ?? r.id) +
                " · " +
                r.role +
                " · " +
                r.n +
                "/" +
                (data?.rows ?? []).reduce((sum, x) => sum + x.n, 0) +
                " partidas",
            )
            .join(" / ")}
          . Frecuencia observada, con muestras pequeñas sujetas a variación.
        </p>
      )}
      {player && (
        <>
          <div className="hbar">
            <select
              aria-label="Cola personal"
              value={queue}
              onChange={(e) => {
                Q(+e.target.value);
                P("");
              }}
            >
              <option value="420">SoloQ</option>
              <option value="440">Flex</option>
              <option value="0">Ambas colas</option>
            </select>
            <select
              aria-label="Periodo personal"
              value={days}
              onChange={(e) => D(+e.target.value)}
            >
              {[90, 30, 7, 0].map((d) => (
                <option key={d} value={d}>
                  {d ? d + " días" : "Historial completo"}
                </option>
              ))}
            </select>
            <select
              aria-label="Rol observado"
              value={role}
              onChange={(e) => R(e.target.value)}
            >
              <option value="">Todos los roles</option>
              {roles.map((r) => (
                <option key={r}>{r}</option>
              ))}
            </select>
            <select
              aria-label="Parche personal"
              value={patch}
              onChange={(e) => P(e.target.value)}
            >
              <option value="">Todo parche</option>
              {(data?.patches || [patch].filter(Boolean)).map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
            {!champion && (
              <>
                <input
                  aria-label="Buscar en historial"
                  placeholder="Campeón"
                  value={search}
                  onChange={(e) => F(e.target.value)}
                />
                <select
                  aria-label="Orden personal"
                  value={order}
                  onChange={(e) => O(e.target.value)}
                >
                  <option value="n">Muestra ↓</option>
                  <option value="wr">WR ↓</option>
                  <option value="last">Actividad ↓</option>
                  <option value="name">Nombre</option>
                </select>
              </>
            )}
          </div>
          {champion && side === "team" && (
            <b>Pool declarado · {player.pool[champion] || "?"}</b>
          )}
          {data?.available ? (
            <>
              <span>
                Riot local · Última en cola{" "}
                {data.cutoff ? date(data.cutoff) : "—"} · Al {date(data.now)} ·
                Cobertura parcial
              </span>
              {rows.length > 0 ? (
                <>
                  <span>Actividad 7 / 30 / 90 días dentro de los filtros</span>
                  <div className="hrows">
                    {rows.map((x) => (
                      <div className="hrow" key={x.id + x.role}>
                        <img
                          width="30"
                          src={"/icons/" + ch[x.id]?.icon}
                          alt=""
                        />
                        <b>
                          {ch[x.id]?.name || x.id} · {x.role}
                        </b>
                        {!champion && side === "team" && (
                          <span>Pool {player.pool[x.id] || "?"}</span>
                        )}
                        <strong>
                          N {x.n} · {x.wins}V/{x.n - x.wins}D · WR{" "}
                          {x.wr.toFixed(1)}%
                        </strong>
                        <span>
                          Última {date(x.last)} · {x.activity.join(" / ")}
                        </span>
                      </div>
                    ))}
                  </div>
                </>
              ) : (
                <p>
                  Sin partidas con estos filtros. El dominio declarado se
                  conserva.
                </p>
              )}
            </>
          ) : (
            <p>
              {report?.key !== key
                ? "Consultando…"
                : data
                  ? "Sin historial local vinculado"
                  : "Historial no disponible"}
            </p>
          )}
        </>
      )}
    </div>
  );
  if (champion)
    return (
      <details className="individual">
        <summary>
          Historial personal · {player?.name || "Elegir jugador"}
        </summary>
        {body}
      </details>
    );
  return (
    <dialog className="scout" ref={modal} onClose={close}>
      <button onClick={close}>Cerrar</button>
      <h2>Jugadores y scouting</h2>
      <small>Historial local · Actualización Riot opcional</small>
      {body}
    </dialog>
  );
}
