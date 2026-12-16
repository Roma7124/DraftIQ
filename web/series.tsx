import { DecisionHistory } from "./decisionHistory";
import { FearlessOutlook } from "./fearlessOutlook";
import { useEffect, useRef, useState } from "react";
import type { Catalog, State } from "./app";
import "./series.css";

export type Decision = {
  id: string;
  reason: string;
  evidence: string;
  baseline: string | null;
};
type Grades = Record<string, Record<string, string>>;
export type Game = {
  number: number;
  side: string;
  winner: "ours" | "rival";
  history: State["history"];
  report: unknown;
  pools: Record<string, string[]>;
  poolGrades?: Grades;
  players?: Record<string, string> | null;
  blocked: string[];
};
export type SeriesInfo = {
  id: number;
  name: string;
  best: number;
  fearless: boolean;
  score: number[];
  finished: boolean;
  archived: boolean;
  games: Game[];
};
type Props = {
  s: State;
  ch: Catalog["champions"];
  send: (cmd: object) => void;
  close: () => void;
  report: (g: Game) => void;
  busy: boolean;
  error: string;
};
const gradeOrder = ["S", "A", "B"];

function GameView({
  s,
  ch,
  game,
  report,
  send,
  busy,
}: Pick<Props, "s" | "ch" | "report" | "send" | "busy"> & { game?: Game }) {
  const series = s.series;
  const number = game?.number ?? (series?.games.length ?? 0) + 1;
  const blocked = game?.blocked ?? s.blocked ?? [];
  const history = game?.history ?? s.history;
  const unavailable = new Set([
    ...blocked,
    ...(game ? [] : history.map((x) => x.id)),
  ]);
  const name = (id: string) => ch[id]?.name ?? id;
  const teams = [true, false];
  const decisions = history.flatMap((a, i) =>
    a.decision
      ? [{ d: a.decision, label: a.pickLabel ?? "Ban · " + (i + 1) }]
      : [],
  );
  const finish = (winner: Game["winner"]) => {
    const who = winner === "ours" ? "nuestro equipo" : "el rival";
    if (
      window.confirm(
        "¿Confirmas que ganó " +
          who +
          "? Se cerrará la partida y se guardará su análisis.",
      )
    )
      send({ op: "finish", winner });
  };
  return (
    <>
      <DecisionHistory history={history} ch={ch} />
      <div className="seriesHeading">
        <b>
          {series ? "G" + number : "Draft individual"} · Nuestro lado{" "}
          {game?.side ?? s.config.side}
        </b>
        {game ? (
          <>
            <span>
              Ganó {game.winner === "ours" ? "nuestro equipo" : "el rival"}
            </span>
            <button className="on" onClick={() => report(game)}>
              Análisis G{number}
            </button>
          </>
        ) : (
          <span>
            {history.length}/{s.turns.length} acciones
          </span>
        )}
      </div>
      {!game &&
        series &&
        !series.finished &&
        history.length === s.turns.length && (
          <div className="seriesScoreEntry">
            <b>Registrar resultado</b>
            <button disabled={busy} onClick={() => finish("ours")}>
              Ganó nuestro equipo
            </button>
            <button disabled={busy} onClick={() => finish("rival")}>
              Ganó el rival
            </button>
          </div>
        )}
      <div className="seriesLineups">
        {teams.map((ours) => (
          <div key={String(ours)}>
            <small>{ours ? "Nuestros picks" : "Picks rivales"}</small>
            <div className="seriesPortraits">
              {history
                .filter((x) => x.op === "pick" && x.ours === ours)
                .map((x) => (
                  <div key={x.id}>
                    {ch[x.id] && <img alt="" src={"/icons/" + ch[x.id].icon} />}
                    <span>
                      {x.pickLabel} · {name(x.id)}
                    </span>
                  </div>
                ))}
              {!history.some((x) => x.op === "pick" && x.ours === ours) && (
                <span>Sin picks</span>
              )}
            </div>
            <p>
              Bans ·{" "}
              {history
                .filter((x) => x.op === "ban" && x.ours === ours)
                .map((x) => name(x.id))
                .join(", ") || "—"}
            </p>
          </div>
        ))}
      </div>
      {series?.fearless && (
        <details className="seriesLocks" open={blocked.length > 0}>
          <summary>Bloqueos Fearless · {blocked.length}</summary>
          {blocked.length === 0 ? (
            <p>Sin bloqueos de partidas anteriores.</p>
          ) : (
            series.games
              .filter((g) => g.number < number)
              .map((g) => (
                <div className="seriesLock" key={g.number}>
                  <b>G{g.number}</b>
                  {teams.map((ours) => (
                    <div key={String(ours)}>
                      {ours ? "Propios" : "Rivales"} ·{" "}
                      {g.history
                        .filter(
                          (x) =>
                            x.ours === ours &&
                            x.op === "pick" &&
                            blocked.includes(x.id),
                        )
                        .map((x) => name(x.id))
                        .join(", ") || "—"}
                    </div>
                  ))}
                </div>
              ))
          )}
        </details>
      )}
      <h3>Pools {game ? "al inicio de G" + number : "disponibles ahora"}</h3>
      <p>
        S · Confort　 A · Competitivo　 B · En entrenamiento. Con 0 o 1 opciones
        declaradas se avisa sin limitar picks legales.
      </p>
      {Object.keys(s.team).map((r) => {
        const player = game ? game.players?.[r] : s.team[r].name;
        const grades = game ? (game.poolGrades?.[r] ?? {}) : s.team[r].pool;
        const ids = game
          ? (game.pools[r] ?? [])
          : Object.keys(grades).filter(
              (c) => gradeOrder.includes(grades[c]) && !unavailable.has(c),
            );
        const sorted = [...ids].sort(
          (a, b) =>
            gradeOrder.indexOf(grades[a]) - gradeOrder.indexOf(grades[b]) ||
            name(a).localeCompare(name(b), "es"),
        );
        return (
          <div key={r} className="seriesPool">
            <b title={player}>
              {r} <small>{player}</small>
            </b>
            <span className={sorted.length <= 1 ? "seriesScarce" : ""}>
              {sorted.length <= 1 ? "⚠ " : ""}
              {sorted.length}
            </span>
            <div>
              {sorted.map((id) => (
                <span className="seriesChamp" key={id}>
                  <b>{grades[id]}</b> {name(id)}
                </span>
              ))}
              {!sorted.length && (
                <span>Sin alternativas declaradas disponibles</span>
              )}
            </div>
          </div>
        );
      })}
      <h3>Decisiones automáticas · {decisions.length}</h3>
      {decisions.length === 0 ? (
        <p>No hay acciones automáticas en esta partida.</p>
      ) : (
        decisions.map(({ d, label }) => (
          <div className="seriesDecision" key={d.id}>
            <b>
              {label} · {name(d.id)} · {d.reason}
            </b>
            <p>{d.evidence}</p>
            <span>
              Referencia de meta ·{" "}
              {d.baseline ? name(d.baseline) : "Sin muestra"}
            </span>
          </div>
        ))
      )}
    </>
  );
}

export function SeriesDialog({
  s,
  ch,
  send,
  close,
  report,
  busy,
  error,
}: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [name, setName] = useState("");
  const [best, setBest] = useState(3);
  const [fearless, setFearless] = useState(false);
  const [selection, select] = useState<{ id: number; number: number }>();
  const [savedAt, saveAt] = useState<number>();
  const current = s.series;
  const saved = (s.saved ?? []).filter((item) => item.id !== current?.id);
  const game =
    (current && selection && selection.id === current.id
      ? current.games.find((g) => g.number === selection.number)
      : undefined) ?? (current?.finished ? current.games.at(-1) : undefined);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  function act(cmd: object) {
    select(undefined);
    saveAt(undefined);
    send(cmd);
  }
  return (
    <dialog
      ref={dialog}
      aria-labelledby="seriesTitle"
      className="seriesModal"
      onClose={close}
    >
      <div className="seriesTop">
        <div>
          <small>ENTRENAMIENTO</small>
          <h2 id="seriesTitle">Series y partidas</h2>
        </div>
        <button onClick={close}>Cerrar</button>
      </div>
      {error && <p role="alert">{error}</p>}
      <div className="seriesColumns">
        <div className="seriesMain">
          {current && (
            <>
              <div className="seriesScore">
                <div>
                  <h3>{current.name}</h3>
                  <span>
                    #{current.id} · BO{current.best} ·{" "}
                    {current.fearless ? "Full Fearless" : "Sin Fearless"} ·{" "}
                    {current.finished ? "Finalizada" : "En curso"}
                  </span>
                </div>
                <div>
                  Nuestro equipo{" "}
                  <b>
                    {current.score[0]} – {current.score[1]}
                  </b>{" "}
                  Rival
                </div>
              </div>
              <div className="seriesTools">
                {!current.finished && (
                  <button
                    className={!game ? "on" : ""}
                    onClick={() => select(undefined)}
                  >
                    Actual · G{current.games.length + 1}
                  </button>
                )}
                {current.games.map((g) => (
                  <button
                    key={g.number}
                    aria-pressed={game === g}
                    className={game === g ? "on" : ""}
                    onClick={() => select({ id: current.id, number: g.number })}
                  >
                    G{g.number} · {g.winner === "ours" ? "Victoria" : "Derrota"}
                  </button>
                ))}
              </div>
            </>
          )}
          {current?.fearless && !current.finished && current.best > 1 && (
            <FearlessOutlook s={s} ch={ch} />
          )}
          <GameView
            s={s}
            ch={ch}
            game={game}
            report={report}
            busy={busy}
            send={act}
          />
        </div>
        <div className="seriesSide">
          {current && (
            <div className="seriesCard">
              <h3>Sesión actual</h3>
              <p>
                Cada acción se guarda en este equipo, incluso antes de registrar
                el ganador.
              </p>
              <div className="seriesTools">
                <button
                  disabled={busy}
                  onClick={() => {
                    saveAt(s.rev + 1);
                    send({ op: "save" });
                  }}
                >
                  Guardar serie
                </button>
                <button
                  disabled={busy}
                  onClick={() => {
                    if (
                      window.confirm(
                        "¿Reiniciar la serie desde G1? La serie anterior quedará guardada.",
                      )
                    )
                      act({ op: "restart" });
                  }}
                >
                  Reiniciar serie
                </button>
                <button
                  disabled={busy}
                  onClick={() => act({ op: "standalone" })}
                >
                  Draft individual
                </button>
              </div>
              {savedAt === s.rev && !error && (
                <span role="status">Serie guardada</span>
              )}
            </div>
          )}
          <form
            className="seriesCard"
            onSubmit={(e) => {
              e.preventDefault();
              if (!busy)
                act({ op: "create", name: name.trim(), best, fearless });
            }}
          >
            <h3>Nueva serie</h3>
            <input
              aria-label="Nombre de serie"
              placeholder="Nombre de serie (opcional)"
              maxLength={80}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <div className="seriesTools">
              <select
                aria-label="Formato de serie"
                value={best}
                onChange={(e) => setBest(Number(e.target.value))}
              >
                {[1, 3, 5].map((n) => (
                  <option key={n} value={n}>
                    BO{n}
                  </option>
                ))}
              </select>
              <label>
                <input
                  type="checkbox"
                  checked={fearless}
                  onChange={(e) => setFearless(e.target.checked)}
                />{" "}
                Full Fearless
              </label>
            </div>
            <p>
              {fearless
                ? "Los picks de ambos equipos se bloquean el resto de la serie. Los bans se reinician en cada partida."
                : "Cada partida comienza con el catálogo completo."}
            </p>
            <button className="primary" type="submit" disabled={busy}>
              Crear serie
            </button>
          </form>
          <div className="seriesCard">
            <h3>Otras series · {saved.length}</h3>
            {!saved.length && <p>No hay otras series guardadas.</p>}
            {saved.map((x) => (
              <div key={x.id} className="seriesStored">
                <b>{x.name}</b>
                <p>
                  #{x.id} · BO{x.best} · {x.score.join(" – ")} ·{" "}
                  {x.fearless ? "Full Fearless" : "Sin Fearless"}
                  {x.finished ? " · Finalizada" : ""}
                  {x.archived ? " · Archivada" : ""}
                </p>
                <div className="seriesTools">
                  <button
                    disabled={busy}
                    onClick={() => act({ op: "resume", id: x.id })}
                  >
                    Continuar
                  </button>
                  {!x.archived && (
                    <button
                      disabled={busy}
                      onClick={() => act({ op: "archive", id: x.id })}
                    >
                      Archivar
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </dialog>
  );
}
