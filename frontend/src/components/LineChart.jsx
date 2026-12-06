import { useEffect, useRef, useState } from "react";

// A small single-series line chart in plain SVG (no chart library).
// points: [{ id, label, value }] in time order.
// Shows a crosshair + tooltip on hover or keyboard focus, labels only the latest
// value, and offers the same numbers as a table underneath.

const H = 220;
const M = { top: 20, right: 28, bottom: 34, left: 46 };

function niceTicks(lo, hi, n = 4) {
  const step = (hi - lo) / n;
  return Array.from({ length: n + 1 }, (_, i) => Math.round((lo + step * i) * 10) / 10);
}

export default function LineChart({
  title, subtitle, points, yMin, yMax, unit = "", band = null, decimals = 1,
}) {
  const wrapRef = useRef(null);
  const [w, setW] = useState(640);
  const [active, setActive] = useState(null); // index of the hovered / focused point

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return undefined;
    const measure = () => setW(Math.max(280, Math.floor(el.clientWidth)));
    measure();
    if (typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // axis ticks are plain numbers (the unit would not fit the margin); everything else keeps the unit
  const num = (v) => Number(v).toFixed(decimals).replace(/\.0+$/, "");
  const fmt = (v) => `${num(v)}${unit}`;
  const innerW = w - M.left - M.right;
  const innerH = H - M.top - M.bottom;
  const n = points.length;
  const x = (i) => M.left + (n === 1 ? innerW / 2 : (innerW * i) / (n - 1));
  const y = (v) => M.top + innerH * (1 - (v - yMin) / (yMax - yMin));
  const ticks = niceTicks(yMin, yMax);

  // show at most ~6 date labels along the bottom
  const every = Math.max(1, Math.ceil(n / 6));
  const path = points.map((p, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join(" ");

  function nearest(clientX) {
    const box = wrapRef.current.getBoundingClientRect();
    const px = clientX - box.left;
    let best = 0;
    let bestD = Infinity;
    points.forEach((_, i) => {
      const d = Math.abs(x(i) - px);
      if (d < bestD) { bestD = d; best = i; }
    });
    return best;
  }

  const last = n - 1;
  const tip = active != null ? points[active] : null;
  const tipLeft = tip ? Math.min(Math.max(x(active), 70), w - 70) : 0;

  return (
    <section className="card chart-card">
      <h3>{title}</h3>
      {subtitle && <p className="muted small chart-sub">{subtitle}</p>}

      <div className="chart-wrap" ref={wrapRef} onPointerLeave={() => setActive(null)}>
        <svg
          width={w}
          height={H}
          role="img"
          aria-label={`${title}. ${n} interview${n > 1 ? "s" : ""}, latest ${fmt(points[last].value)}.`}
        >
          {band && (
            <>
              <rect
                className="chart-band"
                x={M.left} width={innerW}
                y={y(band.hi)} height={Math.max(0, y(band.lo) - y(band.hi))}
              />
              <text className="chart-text" x={M.left + 6} y={y(band.hi) + 14}>{band.label}</text>
            </>
          )}

          {ticks.map((t) => (
            <g key={t}>
              <line className="chart-grid" x1={M.left} x2={w - M.right} y1={y(t)} y2={y(t)} />
              <text className="chart-text" x={M.left - 8} y={y(t) + 4} textAnchor="end">{num(t)}</text>
            </g>
          ))}

          {points.map((p, i) =>
            i % every === 0 || i === last ? (
              <text key={p.id} className="chart-text" x={x(i)} y={H - 10} textAnchor="middle">{p.label}</text>
            ) : null
          )}

          {tip && <line className="chart-cross" x1={x(active)} x2={x(active)} y1={M.top} y2={M.top + innerH} />}

          {n > 1 && <path className="chart-line" d={path} fill="none" />}

          {points.map((p, i) => (
            <circle key={p.id} className={"chart-dot" + (i === active ? " is-active" : "")}
                    cx={x(i)} cy={y(p.value)} r={i === active ? 6 : 4.5} />
          ))}

          {/* the one direct label: the latest value */}
          <text
            className="chart-last"
            x={x(last)}
            y={y(points[last].value) + (n > 1 && points[last - 1].value > points[last].value ? 24 : -12)}
            textAnchor={n === 1 ? "middle" : "end"}
          >
            {fmt(points[last].value)}
          </text>

          {/* hit areas bigger than the marks: pointer finds the nearest point, keyboard focuses each */}
          <rect
            x={M.left - 10} y={M.top - 10} width={innerW + 20} height={innerH + 20}
            fill="transparent"
            onPointerMove={(e) => setActive(nearest(e.clientX))}
            onPointerDown={(e) => setActive(nearest(e.clientX))}
          />
          {points.map((p, i) => (
            <circle
              key={"hit" + p.id} cx={x(i)} cy={y(p.value)} r={14} fill="transparent"
              tabIndex={0}
              aria-label={`Interview ${i + 1}, ${p.label}: ${fmt(p.value)}`}
              onFocus={() => setActive(i)}
              onBlur={() => setActive(null)}
              onPointerEnter={() => setActive(i)}
              style={{ outline: "none" }}
            />
          ))}
        </svg>

        {tip && (
          <div className="chart-tip" style={{ left: tipLeft, top: Math.max(0, y(tip.value) - 64) }} role="status">
            <div className="chart-tip-value">
              <span className="chart-tip-key" aria-hidden="true" />
              {fmt(tip.value)}
            </div>
            <div className="chart-tip-label">Interview {active + 1} · {tip.label}</div>
          </div>
        )}
      </div>

      <details className="chart-table">
        <summary>View as table</summary>
        <table>
          <thead><tr><th>#</th><th>Date</th><th>{title}</th></tr></thead>
          <tbody>
            {points.map((p, i) => (
              <tr key={p.id}><td>{i + 1}</td><td>{p.label}</td><td>{fmt(p.value)}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  );
}
