import type { ReactNode } from "react";

import { AlertTriangleIcon, HelpCircleIcon } from "@/components/ui/Icons";

type BannerTone = "warning" | "error" | "info";

const TONE_CLASSES: Record<BannerTone, string> = {
  warning: "border-amber-200 bg-amber-50 text-amber-950",
  error: "border-rose-200 bg-rose-50 text-rose-950",
  info: "border-sky-200 bg-sky-50 text-sky-950",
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
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={`rounded-lg border p-4 ${TONE_CLASSES[tone]}`}
    >
      <div className="flex items-start gap-3">
        <Icon className="mt-0.5 h-5 w-5 shrink-0" />
        <div className="flex-1 text-sm">
          <p className="font-semibold">{title}</p>
          <p className="mt-1 opacity-90">{description}</p>
          {action ? <div className="mt-3">{action}</div> : null}
        </div>
      </div>
    </div>
  );
}
