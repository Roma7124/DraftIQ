import { useRef, useState } from "react";
import { fraction, type Conditional } from "./conditional";

type RoleEvidence = {
  competitive: number;
  personal: number;
  grade: string;
  provisional: boolean;
  source: string;
  blockedBy: string[];
  completion?: { slots: string[]; champions: string[] };
};
type Entry = {
  id: string;
  name: string;
  count: number;
  total: number;
  legal: boolean;
  eligible: boolean;
  blockers: string[];
  options: string[];
  roles: Record<string, RoleEvidence>;
  perspectives: string[];
  outcome: string;
  group?: string;
  conflict?: { slots: string[]; champions: string[] };
  selectedReason?: string;
  rotation?: { hits: number; adjusted: { hits: number; total: number } | null };
};
export type Explorer = {
  entries: Record<string, Entry>;
  games: number;
  roleGames: number;
  filters: {
    patches: string[];
    role: string | null;
    league: string | null;
    side: string | null;
    mode: string;
    target: boolean;
    training: boolean;
  };
};
const messages: Record<string, string> = {
  USED_PICK: "Ya seleccionado",
  USED_BAN: "Ya baneado",
  FEARLESS: "Bloqueado por Fearless",
  POOL_C: "Categoría C en esta posición",
  POOL_UNCONFIRMED: "Pool sin categoría confirmada admitida en Torneo",
  ROLE_FILTER: "Fuera de la posición filtrada",
  NO_ROLE_EVIDENCE: "Sin evidencia para esta posición bajo estos filtros",
  NO_COMPLETION:
    "Impide completar las cinco plazas con la evidencia y el modo actuales",
  NO_FREE_ROLE: "Sin hueco en las asignaciones viables actuales",
  B_DISABLED: "Categoría B desactivada para recomendaciones propias",
  SECONDARY:
    "Grupo secundario. El panel prioriza el respaldo personal disponible",
  NO_FOLLOW:
    "Sin segundo pick compatible. Otras alternativas sí tienen continuación",
  VISIBLE: "Aparece en el panel principal",
  LIMIT: "Ganó una perspectiva y quedó fuera de las cinco plazas visibles",
  OUTRANKED:
    "Tiene evidencia de perspectiva. Otros candidatos obtuvieron sus plazas",
  NO_SELECTION_SIGNAL:
    "Elegible. Ninguna perspectiva usada en este turno le dio una plaza",
  EXCLUDED: "El motor no lo considera elegible para este turno",
};
const sources: Record<string, string> = {
  confirmed: "Confort confirmado",
  provisional: "Propuesta provisional",
  pending: "Categoría pendiente de confirmar",
  observed: "Experiencia observada",
  competitive: "Solo evidencia competitiva",
  unknown: "Sin información",
};
const norm = (v: string) =>
  v.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
const roleNames = ["TOP", "JG", "MID", "ADC", "SUP", "Sin rol informado"];
const modeLabels: Record<string, string> = {
  meta: "Meta puro",
  personal: "Personalizado",
  tournament: "Torneo",
};

export function AdviceExplorer({
  data,
  conditional,
  pick,
}: {
  data: Explorer;
  conditional?: Conditional;
  pick: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [opened, setOpened] = useState(false);
  const [explain, E] = useState(false),
    [query, Q] = useState(""),
    [selected, S] = useState(""),
    [group, G] = useState("role");
  const all = Object.values(data.entries).sort(
    (a, b) => b.count - a.count || a.name.localeCompare(b.name),
  );
  const eligible = all.filter((x) => x.eligible);
  const shown = (explain ? all : eligible).filter((x) =>
    norm(x.name).includes(norm(query)),
  );
  const groups =
    group === "role"
      ? roleNames
      : [
          ...new Set(eligible.flatMap((x) => x.perspectives)),
          "Sin perspectiva asignada",
        ];
  function open(value: boolean) {
    E(value);
    Q("");
    S("");
    setOpened(true);
    ref.current?.showModal();
  }
  const row = data.entries[selected],
    f = data.filters;
  const button = (x: Entry) => (
    <button
      type="button"
      key={x.id}
      onClick={() => S(x.id)}
      aria-pressed={x.id === selected}
    >
      {x.name}
    </button>
  );
  return (
    <>
      <button className="explorerOpen" onClick={() => open(true)}>
        ¿Por qué no este campeón?
      </button>
      <button className="explorerOpen" onClick={() => open(false)}>
        Ver más alternativas
      </button>
      <dialog
        ref={ref}
        className="adviceExplorer"
        aria-label="Explorar candidatos"
        onClose={() => setOpened(false)}
      >
        <button onClick={() => ref.current?.close()}>Cerrar</button>
        {opened && (
          <>
            <h2>
              {explain
                ? "¿Por qué no este campeón?"
                : "Todas las alternativas elegibles"}
            </h2>
            <p>
              Oracle’s Elixir · {f.target ? "Objetivo" : "Parches"}{" "}
              {f.patches.join(", ") || "sin cobertura"} ·{" "}
              {f.league || "Todas las ligas"} ·{" "}
              {f.side === "Blue"
                ? "Azul"
                : f.side === "Red"
                  ? "Rojo"
                  : "Ambos lados"}{" "}
              · {f.role || "Todos los roles"} · {modeLabels[f.mode]}
              {f.mode === "tournament" && f.training ? " con B" : ""} ·{" "}
              {data.games} partidas filtradas
            </p>
            <div className="advTabs">
              <input
                aria-label="Buscar candidato"
                placeholder="Buscar campeón"
                value={query}
                onChange={(e) => {
                  Q(e.target.value);
                  S("");
                }}
              />
              {!explain && (
                <select
                  aria-label="Agrupar candidatos"
                  value={group}
                  onChange={(e) => G(e.target.value)}
                >
                  <option value="role">Por posición</option>
                  <option value="perspective">Por perspectiva</option>
                </select>
              )}
              <span>
                {shown.length} campeones · {eligible.length} elegibles en el
                turno
              </span>
            </div>
            <div className="explorerGrid">
              <div className="explorerChoices">
                {explain ? (
                  <div className="advTabs">{shown.map(button)}</div>
                ) : (
                  groups.map((g) => {
                    const xs = shown.filter((x) =>
                      group === "role"
                        ? x.options.includes(g) ||
                          (!x.options.length && g === roleNames[5])
                        : x.perspectives.includes(g) ||
                          (!x.perspectives.length &&
                            g === "Sin perspectiva asignada"),
                    );
                    return (
                      xs.length > 0 && (
                        <details key={g} open>
                          <summary>
                            {g} · {xs.length}
                          </summary>
                          <div className="advTabs">{xs.map(button)}</div>
                        </details>
                      )
                    );
                  })
                )}
                {!shown.length && <p>Sin coincidencias.</p>}
              </div>
              <div aria-live="polite">
                {!row ? (
                  <p>
                    Selecciona un campeón para consultar la decisión del motor.
                  </p>
                ) : (
                  <>
                    <h3>{row.name}</h3>
                    <p>
                      {row.legal ? "Legal en el tablero" : "No disponible"} ·{" "}
                      {row.eligible
                        ? "Elegible como recomendación"
                        : "Fuera de la población elegible"}
                    </p>
                    <p>
                      {messages[row.outcome]}
                      {row.selectedReason ? " · " + row.selectedReason : ""}
                    </p>
                    {row.conflict && (
                      <p>
                        Selecciones previas en conflicto ·{" "}
                        {row.conflict.champions.join(", ")} ·{" "}
                        {row.conflict.slots.join(", ") ||
                          "Sin plaza respaldada"}
                      </p>
                    )}
                    {row.blockers.map((code) => (
                      <p key={code}>{messages[code]}</p>
                    ))}
                    <p>
                      {pick ? "Presencia" : "Bans"} ·{" "}
                      {fraction(row.count, row.total)} · Sin filtro de posición
                    </p>
                    <p>
                      {row.perspectives.length
                        ? "Perspectivas con señal · " +
                          row.perspectives.join(", ")
                        : "Sin señal de selección evaluada"}
                    </p>
                    {row.rotation && conditional && (
                      <p>
                        {conditional.ordinal
                          ? "Ordinal del equipo"
                          : conditional.turn}{" "}
                        · {conditional.context} · Bruta{" "}
                        {fraction(row.rotation.hits, conditional.matched)} ·
                        Ajustada{" "}
                        {row.rotation.adjusted
                          ? fraction(
                              row.rotation.adjusted.hits,
                              row.rotation.adjusted.total,
                            )
                          : "Sin datos"}{" "}
                        · Observado {conditional.observed}, reconstruido{" "}
                        {conditional.reconstructed}, apertura{" "}
                        {conditional.opening}, ordinal {conditional.ordinal}
                      </p>
                    )}
                    {!row.rotation && conditional && (
                      <p>
                        {conditional.matched
                          ? "Sin frecuencia disponible para este candidato en el contexto."
                          : "Sin coincidencias de rotación verificables en el contexto."}
                      </p>
                    )}
                    {row.legal &&
                      Object.entries(row.roles).map(([r, v]) => (
                        <div className="advRole" key={r}>
                          <b>{r}</b> · OE{" "}
                          {fraction(v.competitive, data.roleGames)} · SoloQ 90 d{" "}
                          {v.personal || "sin observaciones"} · Pool {v.grade}
                          {v.source ? " · " + sources[v.source] : ""}
                          {!!v.blockedBy.length && (
                            <p>
                              {v.blockedBy.map((k) => messages[k]).join(" · ")}
                            </p>
                          )}
                          {v.completion && (
                            <p>
                              {v.completion.slots.length > 0 &&
                                "Plazas en conflicto · " +
                                  v.completion.slots.join(", ") +
                                  " · "}
                              Selecciones obligatorias ·{" "}
                              {v.completion.champions.join(", ")}
                            </p>
                          )}
                        </div>
                      ))}
                  </>
                )}
              </div>
            </div>
          </>
        )}
      </dialog>
    </>
  );
}
