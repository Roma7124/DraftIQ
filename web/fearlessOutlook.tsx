import { useEffect, useState } from "react";
import type { Catalog, State } from "./app";
type Report = {
  games: number;
  firstImpossible?: { game: number; vacant: string[] } | null;
  dependencyThrough?: number | null;
  impact?: {
    id: string;
    roles: {
      role: string;
      current: boolean;
      series: boolean;
      firstImpossible?: number | null;
    }[];
  } | null;
  blocked: number;
  roles: Record<
    string,
    {
      name: string;
      grades: Record<string, string>;
      historical: string[];
      current: string[];
      future: string[];
    }
  >;
  horizons: {
    game: number;
    ok: boolean;
    vacant: string[];
    contested: string[];
  }[];
  dependencies: string[];
  shared: string[];
  unknownPicks: string[];
  alreadyPicked: string[];
};
export function FearlessOutlook({
  s,
  ch,
}: {
  s: State;
  ch: Catalog["champions"];
}) {
  const [open, O] = useState(false),
    [training, T] = useState(false);
  const [result, R] = useState<{ key: string; data?: Report | null }>();
  const [consume, C] = useState("");
  const key =
    "rev=" +
    s.rev +
    "&training=" +
    training +
    "&consume=" +
    encodeURIComponent(consume);
  useEffect(() => {
    if (!open) return;
    const c = new AbortController();
    fetch("/api/fearless-outlook?" + key, { signal: c.signal })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((data) => {
        if (!c.signal.aborted) R({ key, data });
      })
      .catch(() => {
        if (!c.signal.aborted) R({ key });
      });
    return () => c.abort();
  }, [open, key]);
  const data = result?.key === key ? result.data : undefined;
  const names = (ids: string[]) =>
    ids.map((id) => ch[id]?.name || id).join(", ") || "—";
  return (
    <section className="fearlessOutlook">
      <button onClick={() => O(!open)} aria-expanded={open}>
        Factibilidad Full Fearless
      </button>
      {open && (
        <>
          <label>
            <input
              type="checkbox"
              checked={training}
              onChange={(e) => T(e.target.checked)}
            />{" "}
            Incluir B confirmados
          </label>
          <p>
            Escenario hasta el máximo de partidas restantes. Supone que el rival
            no quita más opciones. La factibilidad no garantiza disponibilidad
            futura.
          </p>
          {!data ? (
            <p>
              {result?.key === key ? "Informe no disponible" : "Consultando…"}
            </p>
          ) : (
            <>
              <p>
                {data.blocked} bloqueos reales de partidas cerradas ·{" "}
                {data.games} partidas como máximo, incluida la actual
              </p>
              {data.firstImpossible && (
                <p>
                  Primer horizonte imposible · G{data.firstImpossible.game} ·{" "}
                  {data.firstImpossible.vacant.join(", ")}
                </p>
              )}
              <label>
                Simular consumo de un pick
                <select value={consume} onChange={(e) => C(e.target.value)}>
                  <option value="">Sin pick hipotético</option>
                  {[
                    ...new Set(
                      Object.values(data.roles).flatMap((r) => r.current),
                    ),
                  ].map((id) => (
                    <option key={id} value={id}>
                      {names([id])}
                    </option>
                  ))}
                </select>
              </label>
              {data.impact?.roles.map((r) => (
                <p key={r.role}>
                  {names([data.impact!.id])} · {r.role} · Actual{" "}
                  {r.current ? "factible" : "imposible"} · Serie restante{" "}
                  {r.series
                    ? "factible"
                    : `imposible${r.firstImpossible ? " desde G" + r.firstImpossible : ""}`}
                </p>
              ))}
              {!!data.dependencies.length && (
                <p>
                  Dependencias hasta G{data.dependencyThrough} ·{" "}
                  {names(data.dependencies)}
                </p>
              )}
              <p>Selecciones propias ya hechas · {names(data.alreadyPicked)}</p>
              {Object.entries(data.roles).map(([r, v]) => (
                <div className="advRole" key={r}>
                  <b>
                    {r} · {v.name}
                  </b>
                  <div>
                    Pool confirmado utilizable hoy ({v.current.length}) ·{" "}
                    {v.current
                      .map((id) => names([id]) + " " + v.grades[id])
                      .join(", ") || "—"}
                  </div>
                  <div>
                    Opciones candidatas para partidas futuras ({v.future.length}
                    ) · {names(v.future)}
                  </div>
                  <div>
                    Bloqueos de partidas cerradas · {names(v.historical)}
                  </div>
                </div>
              ))}
              <p>
                Campeones compartidos entre posiciones · {names(data.shared)}
              </p>
              {data.unknownPicks.length > 0 && (
                <p>
                  Sin posición confirmada o fijada para ·{" "}
                  {names(data.unknownPicks)}
                </p>
              )}
              <ul>
                {data.horizons.map((g) => (
                  <li key={g.game}>
                    Hasta G{g.game} ·{" "}
                    {g.ok
                      ? "Asignación posible en este escenario"
                      : "Sin asignación completa con las opciones actuales"}
                    {!g.ok &&
                      g.vacant.length > 0 &&
                      " · Plazas en conflicto o libres en la asignación de referencia · " +
                        g.vacant.join(", ")}
                    {!g.ok &&
                      g.contested.length > 0 &&
                      " · Selecciones fijadas · " + names(g.contested)}
                  </li>
                ))}
              </ul>
              {data.horizons.at(-1)?.ok && (
                <p>
                  Dependencias para el horizonte completo ·{" "}
                  {names(data.dependencies)}. Retirar cualquiera de estas
                  opciones elimina la solución del escenario.
                </p>
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}
