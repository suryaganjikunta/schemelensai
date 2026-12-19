import type { ReactNode } from "react";

import { AlertTriangleIcon, HelpCircleIcon } from "@/components/ui/Icons";

type BannerTone = "warning" | "error" | "info";

const TONE_CLASSES: Record<
  BannerTone,
  { wrap: string; iconWrap: string }
> = {
  warning: {
    wrap: "border-amber-200 border-l-4 border-l-amber-500 bg-amber-50/90 text-amber-950 shadow-xs",
    iconWrap: "bg-amber-100 text-amber-800",
  },
  error: {
    wrap: "border-rose-200 border-l-4 border-l-rose-600 bg-rose-50/90 text-rose-950 shadow-xs",
    iconWrap: "bg-rose-100 text-rose-700",
  },
  info: {
    wrap: "border-sky-200 border-l-4 border-l-blue-600 bg-sky-50/90 text-sky-950 shadow-xs",
    iconWrap: "bg-blue-100 text-blue-700",
  },
};

export function StateBanner({
  tone = "info",
  title,
  description,
  action,
}: {
  tone?: BannerTone;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  const Icon = tone === "info" ? HelpCircleIcon : AlertTriangleIcon;
  const styles = TONE_CLASSES[tone];
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={`animate-fade-in rounded-xl border p-4 ${styles.wrap}`}
    >
      <div className="flex items-start gap-3">
        <span
          className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${styles.iconWrap}`}
        >
          <Icon className="h-4 w-4" />
        </span>
        <div className="flex-1 text-sm">
          <p className="font-semibold leading-snug">{title}</p>
          <p className="mt-1 leading-relaxed opacity-90">{description}</p>
          {action ? <div className="mt-3">{action}</div> : null}
        </div>
      </div>
    </div>
  );
}
