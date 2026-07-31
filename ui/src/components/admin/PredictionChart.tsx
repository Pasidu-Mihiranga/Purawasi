import { useEffect, useState } from "react";
import { TrendingUp } from "lucide-react";
import { adminForecast, type Forecast } from "@/lib/api";

/** Map a value series to SVG points within a padded viewbox. */
function points(values: number[], x0: number, dx: number, max: number, h: number, pad: number) {
  return values.map((v, i) => {
    const x = x0 + i * dx;
    const y = h - pad - (max ? (v / max) * (h - pad * 2) : 0);
    return [x, y] as const;
  });
}

function path(pts: readonly (readonly [number, number])[]) {
  return pts.map((p, i) => `${i === 0 ? "M" : "L"} ${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(" ");
}

/**
 * Query-volume prediction: historical daily volume (solid) + a trend-based
 * 7-day forecast (dashed). Dependency-free inline SVG, neumorphic styling.
 */
export function PredictionChart() {
  const [fc, setFc] = useState<Forecast | null>(null);
  const [err, setErr] = useState<string | null>(null);
  // The viewBox scales down to the container, so on a narrow screen the axis
  // labels shrink below legibility. Thin them out instead of showing mush.
  const [narrow, setNarrow] = useState(
    () => typeof window !== "undefined" && window.innerWidth < 480,
  );

  useEffect(() => {
    const onResize = () => setNarrow(window.innerWidth < 480);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  useEffect(() => {
    adminForecast().then(setFc).catch((e) => setErr(String(e)));
  }, []);

  if (err) return <p className="text-xs text-muted">Forecast unavailable.</p>;
  if (!fc) return <p className="text-xs text-muted">Loading forecast…</p>;

  const W = 640;
  const H = 200;
  const PAD = 28;
  const hist = fc.history.volume;
  const fore = fc.forecast.volume;
  const all = [...hist, ...fore];
  const max = Math.max(1, ...all);
  const n = all.length;
  const dx = (W - PAD * 2) / Math.max(1, n - 1);

  const histPts = points(hist, PAD, dx, max, H, PAD);
  // Forecast continues from the last historical point for a connected line.
  const forePts = points(fore, PAD + (hist.length - 1) * dx + dx, dx, max, H, PAD);
  const bridge = histPts.length ? [histPts[histPts.length - 1], ...forePts] : forePts;

  const labels = [...fc.history.labels, ...fc.forecast.labels];

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-bold">
          <TrendingUp className="h-4 w-4 text-accent" /> Demand forecast (next {fc.horizon_days} days)
        </div>
        <div className="flex gap-4 text-xs">
          <span className="text-muted">
            Predicted queries:{" "}
            <span className="font-bold text-accent">{fc.predicted_volume_next}</span>
          </span>
          <span className="text-muted">
            Est. cost:{" "}
            <span className="font-bold text-accent-secondary">
              ${fc.predicted_cost_next_usd.toFixed(3)}
            </span>
          </span>
        </div>
      </div>

      <div className="rounded-2xl bg-base p-3 shadow-neu-inset-sm">
        <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img"
             aria-label="Query volume forecast chart">
          {/* gridlines */}
          {[0, 0.5, 1].map((g) => (
            <line key={g} x1={PAD} x2={W - PAD} y1={H - PAD - g * (H - PAD * 2)}
                  y2={H - PAD - g * (H - PAD * 2)} stroke="currentColor"
                  className="text-placeholder/30" strokeWidth={1} />
          ))}
          {/* history (solid, accent) */}
          <g className="text-accent">
            <path d={path(histPts)} fill="none" stroke="currentColor" strokeWidth={2.5}
                  strokeLinejoin="round" strokeLinecap="round" />
            {histPts.map((p, i) => (
              <circle key={i} cx={p[0]} cy={p[1]} r={2.5} fill="currentColor" />
            ))}
          </g>
          {/* forecast (dashed, secondary) */}
          <g className="text-accent-secondary">
            <path d={path(bridge)} fill="none" stroke="currentColor" strokeWidth={2.5}
                  strokeDasharray="6 5" strokeLinejoin="round" strokeLinecap="round" />
            {forePts.map((p, i) => (
              <circle key={i} cx={p[0]} cy={p[1]} r={3} fill="currentColor" />
            ))}
          </g>
          {/* sparse x labels */}
          {labels.map((lab, i) =>
            i % (narrow ? 6 : 3) === 0 || i === labels.length - 1 ? (
              <text key={i} x={PAD + i * dx} y={H - 8} textAnchor="middle"
                    className="fill-muted" style={{ fontSize: narrow ? 14 : 9 }}>
                {lab}
              </text>
            ) : null,
          )}
        </svg>
        <div className="mt-2 flex items-center gap-4 text-[11px] text-muted">
          <span className="flex items-center gap-1">
            <span className="h-1.5 w-4 rounded-full bg-accent" /> Actual
          </span>
          <span className="flex items-center gap-1">
            <span className="h-1.5 w-4 rounded-full bg-accent-secondary opacity-70" /> Predicted
          </span>
        </div>
      </div>
    </div>
  );
}
