import { useRef } from "react";
import type { Catalog } from "./app";

type Sample = { hits: number; total: number };
type Single = { id: string; hits: number; adjusted: Sample | null };
type Fit = { role: string; grade: string; provisional: boolean };
type Duo = {
  ids: [string, string];
  hits: number;
  ordered: number;
  reverse: number;
  adjusted: Sample | null;
  roles: Fit[][];
};
export type Conditional = {
  turn: string;
  block: string | null;
  context: string;
  total: number;
  eligible: number;
  matched: number;
  observed: number;
  reconstructed: number;
  opening: number;
  ordinal: number;
  exactEligible: number;
  exactMatched: number;
  singles: Single[];
  pairs: Duo[];
  note: string;
};
type Champions = Catalog["champions"];

export function fraction(n: number, total: number) {
  return total
    ? n + "/" + total + " · " + ((100 * n) / total).toFixed(1) + "%"
    : "Sin datos";
}
function adjusted(sample: Sample | null) {
  return sample ? fraction(sample.hits, sample.total) : "Sin datos";
}
const ordinalWarning = "Solo ordinal por equipo · sin rotación exacta";

export function SelectionFrequency({
  data,
  id,
}: {
  data: Conditional;
  id: string;
}) {
  const row = data.singles.find((i) => i.id === id);
  if (!row || !data.matched) return null;
  return (
    <div className="frequencyNote">
      <b>
        {data.ordinal ? ordinalWarning : "Frecuencia histórica · " + data.turn}
      </b>
      <p>
        {data.context} · Bruta {fraction(row.hits, data.matched)} · Ajustada por
        disponibilidad {adjusted(row.adjusted)}
      </p>
      <span>
        Consulta la cobertura y el origen en{" "}
        {data.block ? "Parejas" : "Rotación"}. Una muestra pequeña limita la
        interpretación.
      </span>
    </div>
  );
}

function Icon({ id, ch }: { id: string; ch: Champions }) {
  return ch[id] && <img src={"/icons/" + ch[id].icon} alt="" />;
}
function Champion({ id, ch }: { id: string; ch: Champions }) {
  return (
    <b className="frequencyChampion">
      <Icon ch={ch} id={id} />
      {ch[id]?.name ?? id}
    </b>
  );
}
function roleText(r: Fit) {
  return (
    r.role +
    (r.grade && r.grade !== "?" ? " · " + r.grade : "") +
    (r.provisional ? " (provisional)" : "")
  );
}

function Pairs({
  data: d,
  ch,
  inspectPair,
}: {
  data: Conditional;
  ch: Champions;
  inspectPair?: (a: string, b: string) => void;
}) {
  if (!d.block) return null;
  const supported = d.pairs.some((p) => p.hits > 0);
  return (
    <>
      <h3>
        {supported
          ? d.ordinal
            ? "Parejas del mismo equipo"
            : "Parejas históricas"
          : "Parejas compatibles"}
      </h3>
      {!d.pairs.length ? (
        <p>
          Sin parejas compatibles con los filtros y las posiciones actuales.
        </p>
      ) : (
        <>
          <p>
            {supported
              ? "La frecuencia sin orden cuenta cada partida una vez. El desglose distingue el orden mostrado y el inverso."
              : "Solo compatibilidad · Sin respaldo de rotación. El orden mostrado no indica preferencia."}{" "}
            Confirma cada pick por separado en el simulador.
          </p>
          <div className={"duoRow rowHead" + (supported ? "" : " fitOnly")}>
            <span>Campeones y posiciones viables</span>
            {supported && (
              <>
                <span>Bruta sin orden</span>
                <span>En este orden</span>
                <span>Orden inverso</span>
                <span>Ajustada sin orden</span>
              </>
            )}
          </div>
          {d.pairs.map((p) => (
            <div
              key={p.ids.join("-")}
              className={"duoRow" + (supported ? "" : " fitOnly")}
            >
              <div className="duoPicks">
                <div>
                  <Champion ch={ch} id={p.ids[0]} /> +{" "}
                  <Champion ch={ch} id={p.ids[1]} />
                </div>
                <span>
                  {p.roles
                    .map((fit) => fit.map(roleText).join(" + "))
                    .join("  /  ")}
                </span>
                {inspectPair && (
                  <button onClick={() => inspectPair(...p.ids)}>
                    Consultar coexistencia
                  </button>
                )}
              </div>
              {supported &&
                (p.hits ? (
                  <>
                    <b>{fraction(p.hits, d.matched)}</b>
                    <span>{fraction(p.ordered, d.matched)}</span>
                    <span>{fraction(p.reverse, d.matched)}</span>
                    <span>{adjusted(p.adjusted)}</span>
                  </>
                ) : (
                  <span className="fitNotice">
                    Solo compatibilidad · Sin respaldo de rotación
                  </span>
                ))}
            </div>
          ))}
        </>
      )}
    </>
  );
}

export function ConditionalAdvice({
  data: d,
  ch,
  scope,
  inspectPair,
}: {
  data: Conditional;
  ch: Champions;
  scope: string;
  inspectPair?: (a: string, b: string) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const top = d.pairs.find((p) => p.hits > 0);
  const preview = top || d.pairs[0];
  const singles = d.singles.filter((x) => x.hits > 0);
  const title = d.block ? "Parejas · " + d.block : "Rotación · " + d.turn;
  const subtitle = d.ordinal
    ? ordinalWarning
    : d.block && !top
      ? d.pairs.length
        ? "Solo compatibilidad"
        : "Sin parejas"
      : d.matched
        ? d.matched + " en contexto"
        : "Sin muestra";
  return (
    <>
      <button
        className={"conditionalLaunch" + (d.block ? " duoLaunch" : "")}
        onClick={() => dialog.current?.showModal()}
        aria-haspopup="dialog"
      >
        {preview && (
          <div>
            <Icon id={preview.ids[0]} ch={ch} />
            <Icon id={preview.ids[1]} ch={ch} />
          </div>
        )}
        <div>
          <b>{title}</b>
          <span>
            {preview
              ? (ch[preview.ids[0]]?.name || preview.ids[0]) +
                " + " +
                (ch[preview.ids[1]]?.name || preview.ids[1])
              : subtitle}
          </span>
          {preview && <span>{subtitle}</span>}
        </div>
      </button>
      <dialog
        ref={dialog}
        className="conditionalPanel"
        aria-labelledby="conditionalTitle"
      >
        <div className="rotationHeader">
          <div>
            <small>ORACLE’S ELIXIR · HISTORIAL DE DRAFT</small>
            <h2 id="conditionalTitle">{title}</h2>
            <p>{scope}</p>
          </div>
          <button onClick={() => dialog.current?.close()}>Cerrar</button>
        </div>
        <div className="rotationScroll">
          {d.ordinal > 0 && <b className="ordinalWarning">{ordinalWarning}</b>}
          <p className="contextLabel">{d.context}</p>
          <div className="frequencyScope">
            <div>
              <span>Partidas filtradas</span>
              <b>{d.total}</b>
            </div>
            <div>
              <span>Elegibles para esta consulta</span>
              <b>
                {d.eligible} / {d.total}
              </b>
            </div>
            <div>
              <span>Con este contexto</span>
              <b>
                {d.matched} / {d.eligible}
              </b>
            </div>
          </div>
          <p>
            Origen de las coincidencias · Orden observado {d.observed} ·
            Reconstruido {d.reconstructed} · Prioridad y primer pick {d.opening}{" "}
            · Solo ordinal {d.ordinal}
          </p>
          {d.ordinal > 0 && (
            <p>
              Rotación exacta · {d.exactMatched} coincidencias entre{" "}
              {d.exactEligible} partidas con secuencia verificable.
            </p>
          )}
          {d.matched === 1 && (
            <b className="ordinalWarning">
              Un solo caso. No permite establecer una tendencia.
            </b>
          )}
          <Pairs
            data={d}
            ch={ch}
            inspectPair={
              inspectPair &&
              ((a, b) => {
                dialog.current?.close();
                inspectPair(a, b);
              })
            }
          />
          <h3>Frecuencia individual · {d.turn}</h3>
          {singles.length ? (
            <>
              <div className="singleRow rowHead">
                <span>Campeón</span>
                <span>Bruta</span>
                <span>Ajustada por disponibilidad</span>
              </div>
              {singles.map((x) => (
                <div key={x.id} className="singleRow">
                  <Champion ch={ch} id={x.id} />
                  <b>{fraction(x.hits, d.matched)}</b>
                  <span>{adjusted(x.adjusted)}</span>
                </div>
              ))}
            </>
          ) : (
            <p>
              Sin alternativas individuales con frecuencia positiva en este
              contexto.
            </p>
          )}
          <div className="frequencyNote">
            <b>Cobertura y límites</b>
            <p>{d.note}</p>
            <p>
              La frecuencia bruta usa todas las coincidencias. La ajustada exige
              disponibilidad histórica verificable. Las muestras pequeñas son
              frágiles. La frecuencia no demuestra superioridad estratégica.
            </p>
          </div>
        </div>
      </dialog>
    </>
  );
}
