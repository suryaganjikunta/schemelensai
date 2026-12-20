"use client";

import type { DailyCountPoint, DistributionPoint } from "@/types/api";

const BAR_COLORS: Record<string, string> = {
  LIKELY_GENUINE: "bg-emerald-600",
  ELIGIBLE: "bg-emerald-600",
  MISLEADING: "bg-amber-500",
  POTENTIALLY_ELIGIBLE: "bg-sky-600",
  LIKELY_FAKE: "bg-rose-600",
  NOT_ELIGIBLE: "bg-rose-600",
  UNKNOWN_NEEDS_REVIEW: "bg-slate-500",
  INSUFFICIENT_INFORMATION: "bg-amber-500",
  MANUAL_REVIEW: "bg-slate-500",
};

export function HorizontalDistributionChart({
  title,
  subtitle,
  data,
  emptyMessage,
}: {
  title: string;
  subtitle?: string;
  data: DistributionPoint[];
  emptyMessage: string;
}) {
  const total = data.reduce((sum, item) => sum + item.count, 0);
  const maxVal = Math.max(1, ...data.map((d) => d.count));

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
      <h3 className="text-sm font-bold text-[#0f2744]">{title}</h3>
      {subtitle ? <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p> : null}

      {total === 0 ? (
        <div className="mt-4 rounded-lg border border-dashed border-slate-200 bg-slate-50 px-4 py-8 text-center text-xs text-slate-500">
          {emptyMessage}
        </div>
      ) : (
        <div className="mt-4 space-y-3">
          {data.map((item) => {
            const pct = Math.round((item.count / total) * 100);
            const widthPct = Math.max(item.count > 0 ? 4 : 0, Math.round((item.count / maxVal) * 100));
            const colorClass = BAR_COLORS[item.label] ?? "bg-[#1d4ed8]";
            return (
              <div key={item.label} className="space-y-1">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="truncate font-medium text-slate-700">
                    {item.label.replaceAll("_", " ")}
                  </span>
                  <span className="shrink-0 font-mono text-[11px] font-semibold text-[#0f2744]">
                    {item.count} ({pct}%)
                  </span>
                </div>
                <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                  <div
                    className={`h-full rounded-full ${colorClass}`}
                    style={{ width: `${widthPct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function DailyTrendBarChart({
  title,
  subtitle,
  data,
  emptyMessage,
  barColor = "#1d4ed8",
}: {
  title: string;
  subtitle?: string;
  data: DailyCountPoint[];
  emptyMessage: string;
  barColor?: string;
}) {
  const maxVal = Math.max(1, ...data.map((d) => d.count));

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
      <h3 className="text-sm font-bold text-[#0f2744]">{title}</h3>
      {subtitle ? <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p> : null}

      {data.length === 0 ? (
        <div className="mt-4 rounded-lg border border-dashed border-slate-200 bg-slate-50 px-4 py-8 text-center text-xs text-slate-500">
          {emptyMessage}
        </div>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <svg
            viewBox={`0 0 ${Math.max(320, data.length * 46)} 160`}
            className="h-40 w-full min-w-[280px]"
            role="img"
            aria-label={title}
          >
            <line x1="20" y1="128" x2={Math.max(300, data.length * 46 - 10)} y2="128" stroke="#cbd5e1" strokeWidth="1" />
            {data.map((point, idx) => {
              const x = 28 + idx * 44;
              const h = Math.max(6, Math.round((point.count / maxVal) * 96));
              const y = 128 - h;
              return (
                <g key={point.date}>
                  <rect x={x} y={y} width="26" height={h} rx="4" fill={barColor} />
                  <text
                    x={x + 13}
                    y={y - 5}
                    textAnchor="middle"
                    className="fill-[#0f2744] text-[10px] font-semibold"
                  >
                    {point.count}
                  </text>
                  <text
                    x={x + 13}
                    y="145"
                    textAnchor="middle"
                    className="fill-slate-500 text-[9px]"
                  >
                    {point.date.slice(5)}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      )}
    </div>
  );
}
