import type { HighlightSpanItem } from "../types/api";

export type HighlightSegment = {
  text: string;
  span: HighlightSpanItem | null;
};

export const ALLOWED_SCREENSHOT_TYPES = ["image/png", "image/jpeg", "image/webp"] as const;
export const DEFAULT_MAX_SCREENSHOT_BYTES = 5_242_880;

/**
 * Safely split `analyzedText` into exact plain & highlighted segments using backend spans.
 * Clamps bounds and drops overlapping or invalid spans defensively without HTML injection.
 */
export function buildHighlightedTextSegments(
  analyzedText: string,
  spans: HighlightSpanItem[] | null | undefined,
): HighlightSegment[] {
  if (!analyzedText) return [];
  if (!spans || spans.length === 0) {
    return [{ text: analyzedText, span: null }];
  }

  const ordered = spans
    .filter(
      (s) =>
        Number.isInteger(s.start) &&
        Number.isInteger(s.end) &&
        s.start >= 0 &&
        s.end > s.start &&
        s.end <= analyzedText.length,
    )
    .slice()
    .sort((a, b) => a.start - b.start || b.end - a.end);

  const segments: HighlightSegment[] = [];
  let cursor = 0;

  for (const span of ordered) {
    if (span.start < cursor) {
      // Skip overlapping span defensively to keep output exact and non-duplicated.
      continue;
    }
    if (span.start > cursor) {
      segments.push({ text: analyzedText.slice(cursor, span.start), span: null });
    }
    segments.push({ text: analyzedText.slice(span.start, span.end), span });
    cursor = span.end;
  }

  if (cursor < analyzedText.length) {
    segments.push({ text: analyzedText.slice(cursor), span: null });
  }
  return segments;
}

export function validateScreenshotFileClient(
  file: { name: string; type: string; size: number },
  maxBytes: number = DEFAULT_MAX_SCREENSHOT_BYTES,
): { ok: true } | { ok: false; reason: string } {
  if (!file || file.size <= 0) {
    return { ok: false, reason: "Selected file is empty." };
  }
  if (file.size > maxBytes) {
    const maxMb = (maxBytes / (1024 * 1024)).toFixed(1);
    return {
      ok: false,
      reason: `Screenshot exceeds maximum allowed size of ${maxMb} MB.`,
    };
  }
  const normalizedType = (file.type || "").toLowerCase().trim();
  const effectiveType = normalizedType === "image/jpg" ? "image/jpeg" : normalizedType;
  const lowerName = (file.name || "").toLowerCase();
  const extOk =
    lowerName.endsWith(".png") ||
    lowerName.endsWith(".jpg") ||
    lowerName.endsWith(".jpeg") ||
    lowerName.endsWith(".webp");

  if (effectiveType && !(ALLOWED_SCREENSHOT_TYPES as readonly string[]).includes(effectiveType)) {
    return {
      ok: false,
      reason: "Unsupported image format. Upload a PNG, JPEG, or WebP screenshot.",
    };
  }
  if (!effectiveType && !extOk) {
    return {
      ok: false,
      reason: "Unsupported image format. Upload a PNG, JPEG, or WebP screenshot.",
    };
  }
  return { ok: true };
}

export function getRiskScoreTheme(score: number): {
  level: "low" | "medium" | "high";
  barClass: string;
  textClass: string;
  badgeClass: string;
} {
  if (score >= 60) {
    return {
      level: "high",
      barClass: "bg-rose-600",
      textClass: "text-rose-800",
      badgeClass: "border-rose-300 bg-rose-50 text-rose-900",
    };
  }
  if (score >= 30) {
    return {
      level: "medium",
      barClass: "bg-amber-500",
      textClass: "text-amber-900",
      badgeClass: "border-amber-300 bg-amber-50 text-amber-950",
    };
  }
  return {
    level: "low",
    barClass: "bg-emerald-600",
    textClass: "text-emerald-800",
    badgeClass: "border-emerald-300 bg-emerald-50 text-emerald-900",
  };
}
