import { useState } from "react";
import type { Catalog, State } from "./app";

type Choice = {
  id: string;
  reason: string;
  intent?: string;
  intentRole?: string;
  count: number;
  total: number;
  risk?: string[];
  options: { role: string; grade: string }[];
  usedRelation?: {
    type: string;
    other: number;
    role: string;
    wins: number;
    n: number;
    delta_a: number;
  };
  reserve?: { role: string; options: string[]; singleLoss: string[] };
};
export type DraftAudit = {
  mode?: string;
  training?: boolean;
  selected?: string[];
  warnings?: string[];
  shown?: {
    schema: number;
    engine: string;
    revision: number;
    side: string;
    options: { policy: string; mode: string; training: boolean };
    scope?: {
      version?: string;
      meta?: { patches: string[] };
      relations?: { window: string; patches: string[]; cutoff: string };
    };
    choices: Choice[];
    blocked: string[];
  };
  final?: {
    op: string;
    id: string;
    origin: "accepted" | "manual_match" | "manual_other";
  };
};
const origin = {
  accepted: "Recomendación aceptada",
  manual_match: "Selección manual coincidente",
  manual_other: "Selección manual diferente",
};

export function DecisionHistory({
  history,
  ch,
}: {
  history: State["history"];
  ch: Catalog["champions"];
}) {
  const [selected, S] = useState("");
  const turns = history.flatMap((x, i) =>
    x.audit ? [{ action: x, audit: x.audit, index: i }] : [],
  );
  if (!turns.length) return null;
  const turn = turns.find((x) => String(x.index) === selected) ?? turns.at(-1);
  const record = turn?.audit.shown;
  const name = (id: string) => ch[id]?.name || id;
  return (
    <details className="decisionHistory">
      <summary>Historial de recomendaciones</summary>
      <label>
        Turno guardado{" "}
        <select
          value={String(turn?.index ?? "")}
          onChange={(e) => S(e.target.value)}
        >
          {turns.map(({ action, index }) => (
            <option value={index} key={index}>
              {index + 1} · {action.pickLabel || action.op} · {name(action.id)}
            </option>
          ))}
        </select>
      </label>
      {turn && (
        <p>
          {turn.audit.final
            ? origin[turn.audit.final.origin]
            : "Traza anterior o incompleta"}
          {" · "}
          {name(turn.action.id)}
        </p>
      )}
      {record ? (
        <>
          <p>
            Motor {record.engine} · {record.options.policy} ·{" "}
            {record.options.mode} · Admitir B{" "}
            {record.options.training ? "sí" : "no"}
            {" · Revisión "}
            {record.revision}
            {" · "}
            {record.blocked.length} bloqueos Fearless.
          </p>
          <p>
            Datos {record.scope?.version || "sin versión"} · Meta{" "}
            {record.scope?.meta?.patches.join(", ") || "—"}
            {record.scope?.relations &&
              " · Relaciones " +
                record.scope.relations.window +
                ": " +
                record.scope.relations.patches.join(", ") +
                " · corte " +
                record.scope.relations.cutoff}
          </p>
          <ol>
            {record.choices.map((x) => (
              <li key={x.id}>
                <b>
                  {name(x.id)} · {x.reason}
                </b>
                {" · "}
                {x.options.map((o) => o.role + " " + o.grade).join(", ")}
                {" · Prioridad "}
                {x.count}/{x.total}
                {x.usedRelation && (
                  <>
                    {" · "}
                    {x.usedRelation.type} con{" "}
                    {name(String(x.usedRelation.other))} {x.usedRelation.wins}/
                    {x.usedRelation.n}
                    {" · Δ "}
                    {x.usedRelation.delta_a.toFixed(1)} pp
                  </>
                )}
                {x.reserve && (
                  <>
                    {" · Reserva "}
                    {x.reserve.role}:{" "}
                    {x.reserve.options.map(name).join(", ") || "sin opciones"}
                    {x.reserve.singleLoss.length > 0 &&
                      " · pérdidas críticas: " +
                        x.reserve.singleLoss.map(name).join(", ")}
                  </>
                )}
              </li>
            ))}
          </ol>
        </>
      ) : (
        <p>
          {turn?.audit.selected?.map(name).join(", ") ||
            "Sin alternativas guardadas."}
          {" · "}La evidencia no se recalcula.
        </p>
      )}
    </details>
  );
}
