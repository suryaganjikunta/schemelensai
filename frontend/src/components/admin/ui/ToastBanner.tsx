"use client";

import { CloseIcon } from "@/components/ui/Icons";

export type ToastNotice = {
  tone: "success" | "error" | "info";
  text: string;
};

const TONE_CLASSES: Record<ToastNotice["tone"], string> = {
  success: "border-emerald-200 bg-emerald-50 text-emerald-900",
  error: "border-rose-200 bg-rose-50 text-rose-900",
  info: "border-blue-200 bg-blue-50 text-[#0f2744]",
};

export function ToastBanner({
  toast,
  onDismiss,
}: {
  toast: ToastNotice | null;
  onDismiss: () => void;
}) {
  if (!toast) return null;
  return (
    <div
      role={toast.tone === "error" ? "alert" : "status"}
      className={`flex items-start justify-between gap-3 rounded-xl border px-4 py-3 text-xs font-medium shadow-xs ${TONE_CLASSES[toast.tone]}`}
    >
      <span>{toast.text}</span>
      <button
        type="button"
        onClick={onDismiss}
        aria-label="Dismiss notification"
        className="shrink-0 rounded p-0.5 hover:bg-black/5"
      >
        <CloseIcon className="h-4 w-4" />
      </button>
    </div>
  );
}
