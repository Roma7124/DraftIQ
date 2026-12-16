import { useEffect, useState } from "react";
import type { Catalog, State } from "./app";

type Roster = {
  name: string;
  players: Record<string, string>;
  hours: number;
  last: number | null;
};
type Job = {
  players: string[];
  index: number;
  queue: number;
  offset: number;
  new: number;
  reused: number;
  status: string;
  message: string;
  finished?: number;
};
type Profile = {
  checked: number;
  ranks: {
    queueType: string;
    tier: string;
    rank: string;
    leaguePoints: number;
  }[];
  masteries: {
    championId: number;
    championPoints: number;
    championLevel: number;
  }[];
};
type Status = { job: Job | null; rosters: Roster[] };
async function call<T>(path: string, data?: object): Promise<T> {
  const r = await fetch(
    "/api/scouting" + path,
    data === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        },
  );
  if (!r.ok) {
    const error = await r.json().catch(() => null);
    throw new Error(
      typeof error?.detail === "string"
        ? error.detail
        : "Scouting en vivo no disponible",
    );
  }
  return r.json();
}
const date = (t: number) =>
  new Date(t * 1000).toLocaleString("es-BO", { timeZone: "America/La_Paz" });

export function LiveScouting({
  s,
  ch,
  player,
  refresh,
  activate,
}: {
  s: State;
  ch: Catalog["champions"];
  player?: string;
  refresh: () => void;
  activate: (name: string) => Promise<void>;
}) {
  const [status, update] = useState<Status>();
  const [error, showError] = useState("");
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [name, setName] = useState("");
  const [players, setPlayers] = useState<Record<string, string>>({});
  const [hours, setHours] = useState(0);
  const [report, setReport] = useState<{
    name: string;
    profile: Profile | null;
  }>();
  const job = status?.job;
  const running = job?.status === "running";
  const changed = job?.status === "done" ? job.finished : undefined;
  const draft = s.history.length > 0 && s.history.length < s.turns.length;
  const refreshStatus = () =>
    call<Status>("")
      .then(update)
      .catch(() => {});
  useEffect(() => {
    if (!open) return;
    let alive = true;
    const poll = () =>
      call<Status>("")
        .then((d) => {
          if (alive) update(d);
        })
        .catch(() => {});
    void poll();
    const timer = setInterval(poll, 1500);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [open]);
  useEffect(() => {
    if (!open || !player) return;
    let alive = true;
    void call<Profile | null>("/profile", { players: [player] })
      .then((profile) => {
        if (alive) setReport({ name: player, profile });
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [open, player, changed]);
  useEffect(() => {
    if (changed) refresh();
  }, [changed]);
  const profile = report?.name === player ? report?.profile : null;
  async function send(path: string, data: object) {
    if (busy) return;
    setBusy(true);
    showError("");
    try {
      await call(path, data);
      await refreshStatus();
    } catch (e) {
      showError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  function load(r?: Roster) {
    setName(r?.name ?? "");
    setPlayers(r?.players ?? {});
    setHours(r?.hours ?? 0);
  }
  return (
    <div className="frequencyNote">
      <button onClick={() => setOpen(!open)} aria-expanded={open}>
        Actualización Riot y plantillas
      </button>
      {open && (
        <div>
          {!status && (
            <p>
              Servicio local de Riot no disponible. El historial guardado sigue
              accesible.
            </p>
          )}
          {draft && <p>Actualizaciones en pausa durante el draft.</p>}
          <div className="hbar">
            <button
              disabled={!status || !player || draft || running || busy}
              onClick={() => send("/start", { players: [player] })}
            >
              Actualizar jugador
            </button>
            <button
              disabled={!status || draft || running || busy}
              onClick={() =>
                send("/start", {
                  players: Object.values(s.team).map((p) => p.name),
                })
              }
            >
              Actualizar equipo propio
            </button>
            <button
              disabled={!running || busy}
              onClick={() => send("/cancel", {})}
            >
              Cancelar sincronización
            </button>
            <button
              disabled={!job || job.status !== "paused" || draft || busy}
              onClick={() => send("/resume", {})}
            >
              Reanudar sincronización
            </button>
          </div>
          {job && (
            <p role="status">
              {job.status === "done"
                ? "Completada"
                : running
                  ? "Descargando"
                  : "Pausada"}{" "}
              · {job.index}/{job.players.length} jugadores · {job.new} nuevas ·{" "}
              {job.reused} reutilizadas
              {running &&
                job.queue < 2 &&
                " · " +
                  (job.queue === 0 ? "SoloQ" : "Flex") +
                  " · " +
                  job.offset +
                  " IDs revisados"}
              {job.message && " · " + job.message}
              {job.finished && " · " + date(job.finished)}
            </p>
          )}
          {error && <p role="alert">{error}</p>}
          {profile && (
            <div>
              <h3>Rango y maestría acumulada</h3>
              <p>
                Última actualización · {date(profile.checked)} ·{" "}
                {profile.masteries.length} campeones con maestría
              </p>
              {profile.ranks
                .filter((r) =>
                  ["RANKED_SOLO_5x5", "RANKED_FLEX_SR"].includes(r.queueType),
                )
                .map((r) => (
                  <p key={r.queueType}>
                    {r.queueType === "RANKED_SOLO_5x5" ? "SoloQ" : "Flex"} ·{" "}
                    {r.tier} {r.rank} · {r.leaguePoints} LP
                  </p>
                ))}
              {!profile.ranks.some((r) =>
                ["RANKED_SOLO_5x5", "RANKED_FLEX_SR"].includes(r.queueType),
              ) && <p>Sin rango SoloQ o Flex disponible.</p>}
              <details>
                <summary>Maestrías por campeón</summary>
                {[...profile.masteries]
                  .sort((a, b) => b.championPoints - a.championPoints)
                  .map((m) => (
                    <div key={m.championId}>
                      {ch[m.championId]?.name ?? m.championId} · Nivel{" "}
                      {m.championLevel} ·{" "}
                      {m.championPoints.toLocaleString("es-BO")} puntos
                    </div>
                  ))}
              </details>
            </div>
          )}
          <h3>Plantillas de scouting</h3>
          <div className="hbar">
            <select
              aria-label="Plantillas guardadas"
              value={status?.rosters.some((r) => r.name === name) ? name : ""}
              onChange={(e) =>
                load(status?.rosters.find((r) => r.name === e.target.value))
              }
            >
              <option value="">Nueva plantilla</option>
              {status?.rosters.map((r) => (
                <option key={r.name}>{r.name}</option>
              ))}
            </select>
            <input
              aria-label="Nombre de plantilla"
              placeholder="Nombre de plantilla"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <select
              aria-label="Frecuencia de actualización"
              value={hours}
              onChange={(e) => setHours(+e.target.value)}
            >
              <option value={0}>Automática desactivada</option>
              {[6, 12, 24].map((h) => (
                <option key={h} value={h}>
                  Cada {h} horas
                </option>
              ))}
            </select>
          </div>
          <div className="hbar">
            {Object.keys(s.team).map((r) => (
              <input
                key={r}
                aria-label={"Riot ID en plantilla " + r}
                placeholder={r + " · nombre#tag"}
                value={players[r] ?? ""}
                onChange={(e) =>
                  setPlayers({ ...players, [r]: e.target.value })
                }
              />
            ))}
          </div>
          <div className="hbar">
            <button
              onClick={() =>
                setPlayers(
                  Object.fromEntries(
                    Object.entries(s.rival).map(([r, p]) => [r, p.name]),
                  ),
                )
              }
            >
              Usar selección rival actual
            </button>
            <button
              disabled={!status || busy || !name.trim()}
              onClick={() => send("/roster", { name, players, hours })}
            >
              Guardar plantilla
            </button>
            <button
              disabled={
                !status?.rosters.some((r) => r.name === name) ||
                draft ||
                running ||
                busy
              }
              onClick={() => send("/start", { players: [], roster: name })}
            >
              Actualizar plantilla guardada
            </button>
            <button
              disabled={
                !status?.rosters.some((r) => r.name === name) || draft || busy
              }
              onClick={() => activate(name)}
            >
              Activar plantilla rival
            </button>
          </div>
          {status?.rosters.find((r) => r.name === name)?.last && (
            <p>
              Último intento de la plantilla ·{" "}
              {date(status.rosters.find((r) => r.name === name)!.last!)}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
