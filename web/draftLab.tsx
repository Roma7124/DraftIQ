import { useEffect, useRef, useState } from "react";
import type { Catalog } from "./app";
import { fraction } from "./conditional";

type LabRow = {
  role: string;
  other_role: string;
  type: string;
  n: number;
  wins: number;
  losses: number;
  wr: number;
  base_a: { wr: number; n: number };
  delta_a: number;
};
type Report = {
  patch: string;
  patches: string[];
  source: string;
  version: string;
  period: [string | null, string | null];
  eligible: number;
  n: { picks: number; bans: number; presence: number };
  champions: ({ picks: number; bans: number; presence_count: number } | null)[];
  pools: {
    verified: boolean;
    manual_grade: string | null;
    provisional: string | null;
  }[];
  fits: boolean;
  rows: LabRow[];
};
const roles = ["TOP", "JG", "MID", "ADC", "SUP"];
const types: Record<string, string> = {
  direct: "Counter directo",
  indirect: "Cruce indirecto",
  synergy: "Sinergia",
};

export function DraftLab({
  ch,
  patches,
  leagues,
  close,
}: {
  ch: Catalog["champions"];
  patches: string[];
  leagues: string[];
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [a, A] = useState(""),
    [b, B] = useState("");
  const [role, R] = useState("ADC"),
    [other, O] = useState("SUP");
  const [patch, P] = useState(""),
    [league, L] = useState(""),
    [window, W] = useState("target");
  const [result, D] = useState<{
    key: string;
    data?: Report;
    error?: string;
  }>();
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  const q = new URLSearchParams({ a, b, role, other_role: other, window });
  if (patch) q.set("patch", patch);
  if (league) q.set("league", league);
  const key = q.toString();
  useEffect(() => {
    if (!a || !b || a === b) return;
    const c = new AbortController();
    fetch("/api/draft-lab?" + key, { signal: c.signal })
      .then(async (r) => {
        const value = await r.json();
        if (!r.ok) throw Error(value.detail || "Datos no disponibles");
        if (!c.signal.aborted) D({ key, data: value });
      })
      .catch((e: Error) => {
        if (!c.signal.aborted) D({ key, error: e.message });
      });
    return () => c.abort();
  }, [key, a, b]);
  const d = result?.key === key ? result.data : undefined;
  const ordered = Object.entries(ch).sort(([, x], [, y]) =>
    x.name.localeCompare(y.name),
  );
  return (
    <dialog ref={dialog} onClose={close} className="scout draftLab">
      <button onClick={() => dialog.current?.close()}>
        Cerrar laboratorio
      </button>
      <h2>Laboratorio competitivo</h2>
      <p>
        Comparación independiente del simulador. Las relaciones son
        descriptivas.
      </p>
      <div className="contextLabFilters">
        <label>
          Campeón A{" "}
          <select value={a} onChange={(e) => A(e.target.value)}>
            <option value="">Selecciona A</option>
            {ordered.map(([id, c]) => (
              <option value={id} key={id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Rol A{" "}
          <select value={role} onChange={(e) => R(e.target.value)}>
            {roles.map((r) => (
              <option key={r}>{r}</option>
            ))}
          </select>
        </label>
        <label>
          Campeón B{" "}
          <select value={b} onChange={(e) => B(e.target.value)}>
            <option value="">Selecciona B</option>
            {ordered.map(([id, c]) => (
              <option value={id} key={id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Rol B{" "}
          <select value={other} onChange={(e) => O(e.target.value)}>
            {roles.map((r) => (
              <option key={r}>{r}</option>
            ))}
          </select>
        </label>
        <label>
          Parche del laboratorio{" "}
          <select value={patch} onChange={(e) => P(e.target.value)}>
            <option value="">Objetivo configurado</option>
            {patches.map((p) => (
              <option key={p}>{p}</option>
            ))}
          </select>
        </label>
        <label>
          Liga del laboratorio{" "}
          <select value={league} onChange={(e) => L(e.target.value)}>
            <option value="">Todas</option>
            {leagues.map((l) => (
              <option key={l}>{l}</option>
            ))}
          </select>
        </label>
        <label>
          Ventana del laboratorio{" "}
          <select value={window} onChange={(e) => W(e.target.value)}>
            <option value="target">Parche elegido</option>
            <option value="3patch">3 parches</option>
            <option value="5patch">5 parches</option>
            <option value="90d">90 días</option>
            <option value="180d">180 días</option>
          </select>
        </label>
      </div>
      {!d ? (
        <p>
          {!a || !b || a === b
            ? "Elige dos campeones distintos."
            : result?.key === key
              ? result.error
              : "Consultando…"}
        </p>
      ) : (
        <>
          <p>
            {d.source} · {d.version} · Prioridad en {d.patch}
          </p>
          {d.champions.map((m, i) => (
            <p key={i}>
              <b>{ch[i ? b : a]?.name}</b> ·{" "}
              {m
                ? "Picks " +
                  fraction(m.picks, d.n.picks) +
                  " · Bans " +
                  fraction(m.bans, d.n.bans) +
                  " · Presencia " +
                  fraction(m.presence_count, d.n.presence)
                : "Sin datos"}
              {" · Pool: "}
              {d.pools[i].verified
                ? "confirmado " + d.pools[i].manual_grade
                : d.pools[i].provisional
                  ? "propuesta " + d.pools[i].provisional
                  : "sin confirmación"}
            </p>
          ))}
          <p>
            {d.fits
              ? "La pareja ocupa dos posiciones distintas con pools confirmados."
              : "No se acredita una pareja de posiciones distintas con ambos pools confirmados."}
          </p>
          <p>
            Relaciones {d.patches.join(", ") || "sin parches"} ·{" "}
            {d.period[0] || "—"} a {d.period[1] || "—"}
            {" · "}
            {d.eligible} partidas elegibles, sin atribución causal.
          </p>
          {d.rows.map((r) => (
            <p key={r.type}>
              <b>
                {types[r.type]}: {r.role} / {r.other_role}
              </b>
              {" · N "}
              {r.n}
              {" · W/L "}
              {r.wins}/{r.losses}
              {" · WR "}
              {r.wr.toFixed(1)}%{" · Base "}
              {r.base_a.wr.toFixed(1)}% (N {r.base_a.n}){" · Δ "}
              {r.delta_a.toFixed(1)} pp
            </p>
          ))}
          {!d.rows.length && (
            <p>Sin observaciones para estos roles y esta ventana.</p>
          )}
        </>
      )}
    </dialog>
  );
}
