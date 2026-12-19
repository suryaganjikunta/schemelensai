"use client";

import Link from "next/link";
import { useEffect, useState, type ChangeEvent, type FormEvent } from "react";

import { useLanguage } from "@/components/i18n/LanguageProvider";
import { VerificationBadge } from "@/components/ui/Badges";
import {
  AlertTriangleIcon,
  CheckCircleIcon,
  ExternalLinkIcon,
  HelpCircleIcon,
  ShieldCheckIcon,
  XCircleIcon,
} from "@/components/ui/Icons";
import { StateBanner } from "@/components/ui/StateBanner";
import { VoiceSpeechControls } from "@/components/ui/VoiceSpeechControls";
import { pickLocalized, toVerifyApiLanguage, UI_COPY, withLang } from "@/lib/i18n";
import { buildVerificationSpeechScript } from "@/lib/speechTts";
import {
  buildHighlightedTextSegments,
  DEFAULT_MAX_SCREENSHOT_BYTES,
  getRiskScoreTheme,
  validateScreenshotFileClient,
} from "@/lib/verificationUi";
import type {
  ApiEnvelope,
  ClaimCheckStatus,
  Language,
  MessageChannel,
  MessageVerifyResult,
  OcrCapabilityStatus,
  OcrExtractionMetadata,
  ScreenshotVerifyResult,
  UrlTrustStatus,
  VerificationVerdict,
} from "@/types/api";

const VERDICT_THEMES: Record<
  VerificationVerdict,
  { badge: string; banner: string; iconWrap: string }
> = {
  LIKELY_GENUINE: {
    badge: "border-emerald-300 bg-emerald-50 text-emerald-900",
    banner: "border-emerald-200 bg-gradient-to-r from-emerald-50 to-white",
    iconWrap: "bg-emerald-100 text-emerald-800",
  },
  MISLEADING: {
    badge: "border-amber-300 bg-amber-50 text-amber-950",
    banner: "border-amber-200 bg-gradient-to-r from-amber-50 to-white",
    iconWrap: "bg-amber-100 text-amber-900",
  },
  LIKELY_FAKE: {
    badge: "border-rose-300 bg-rose-50 text-rose-900",
    banner: "border-rose-200 bg-gradient-to-r from-rose-50 to-white",
    iconWrap: "bg-rose-100 text-rose-800",
  },
  UNKNOWN_NEEDS_REVIEW: {
    badge: "border-slate-300 bg-slate-100 text-slate-900",
    banner: "border-slate-200 bg-gradient-to-r from-slate-50 to-white",
    iconWrap: "bg-slate-200 text-slate-800",
  },
};

const CLAIM_STATUS_BADGE: Record<ClaimCheckStatus, string> = {
  SUPPORTED: "border-emerald-300 bg-emerald-50 text-emerald-900",
  CONTRADICTED: "border-rose-300 bg-rose-50 text-rose-900",
  UNVERIFIED: "border-amber-300 bg-amber-50 text-amber-950",
};

const URL_STATUS_BADGE: Record<UrlTrustStatus, string> = {
  OFFICIAL_MATCHED: "border-emerald-300 bg-emerald-50 text-emerald-900",
  OFFICIAL_GOV_DOMAIN: "border-sky-300 bg-sky-50 text-sky-900",
  URL_SHORTENER: "border-amber-300 bg-amber-50 text-amber-950",
  SUSPICIOUS_DOMAIN: "border-rose-300 bg-rose-50 text-rose-900",
  UNVERIFIED_EXTERNAL: "border-slate-300 bg-slate-100 text-slate-800",
};

function VerdictIcon({ verdict }: { verdict: VerificationVerdict }) {
  if (verdict === "LIKELY_GENUINE") return <CheckCircleIcon className="h-5 w-5" />;
  if (verdict === "LIKELY_FAKE") return <XCircleIcon className="h-5 w-5" />;
  if (verdict === "MISLEADING") return <AlertTriangleIcon className="h-5 w-5" />;
  return <HelpCircleIcon className="h-5 w-5" />;
}

const SAMPLE_MESSAGES_BY_LANG: Record<
  Language,
  { genuine: string; scam: string; misleading: string }
> = {
  en: {
    genuine:
      "Under PM-KISAN, eligible landholding farmer families receive ₹6,000 per year in three installments of ₹2,000 via DBT. Verify status strictly on https://pmkisan.gov.in/",
    scam:
      "URGENT PM-KISAN Diwali bonus ₹6,000! Pay ₹199 registration fee via UPI and send your OTP to http://pmkisan-bonus-claim.xyz/apply",
    misleading:
      "PM-KISAN now pays ₹15,000 per year with no e-KYC or documents required! Check here: https://bit.ly/pmkisan-2026",
  },
  te: {
    genuine:
      "పీఎం కిసాన్ కింద అర్హత కలిగిన రైతు కుటుంబాలకు సంవత్సరానికి రూ. 6,000 మూడు సమాన వాయిదాలలో DBT ద్వారా జమ అవుతాయి. అధికారిక పోర్టల్: https://pmkisan.gov.in/",
    scam:
      "పీఎం కిసాన్ రూ. 6,000 బోనస్! వెంటనే రూ. 199 రిజిస్ట్రేషన్ ఫీజు యూపీఐ ద్వారా చెల్లించి ఓటీపీ పంపండి http://pmkisan-bonus.xyz/apply",
    misleading:
      "పీఎం కిసాన్ ఇకపై ప్రతి నెలా రూ. 6,000 ఇస్తుంది! ఎలాంటి e-KYC అవసరం లేదు! చూడండి https://bit.ly/pmkisan-te",
  },
  hi: {
    genuine:
      "पीएम-किसान योजना के अंतर्गत पात्र किसान परिवारों को प्रति वर्ष ₹6,000 की सहायता तीन किस्तों में सीधे बैंक खाते में मिलती है। आधिकारिक पोर्टल: https://pmkisan.gov.in/",
    scam:
      "तत्काल सूचना! पीएम-किसान बोनस ₹6,000 पाने के लिए अभी ₹199 रजिस्ट्रेशन फीस UPI से भरें और OTP बताएं http://pmkisan-bonus.xyz/pay",
    misleading:
      "पीएम-किसान में अब हर महीने ₹6,000 मिलेंगे और e-KYC की जरूरत नहीं है! देखें https://bit.ly/pmkisan-hi",
  },
};

function readFileAsBase64(file: File, errorMsg: string): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        resolve(reader.result);
      } else {
        reject(new Error(errorMsg));
      }
    };
    reader.onerror = () => reject(new Error(errorMsg));
    reader.readAsDataURL(file);
  });
}

function hasNonEnglishOcrPack(langs: string[], lang: Language): boolean {
  if (lang === "en") return true;
  return langs.some((code) => code.toLowerCase().startsWith(lang));
}

export function MessageVerifier({ initialLang }: { initialLang?: Language }) {
  const { lang: ctxLang } = useLanguage();
  const lang = ctxLang ?? initialLang ?? "en";
  const copy = UI_COPY[lang];
  const samples = SAMPLE_MESSAGES_BY_LANG[lang];

  const [mode, setMode] = useState<"text" | "screenshot">("text");
  const [message, setMessage] = useState("");
  const [channel, setChannel] = useState<MessageChannel>("WHATSAPP");

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [ocrStatus, setOcrStatus] = useState<OcrCapabilityStatus | null>(null);
  const [ocrStatusLoading, setOcrStatusLoading] = useState(true);
  const [ocrStatusError, setOcrStatusError] = useState<string | null>(null);
  const [showRawOcr, setShowRawOcr] = useState(false);

  const [loading, setLoading] = useState(false);
  const [errorState, setErrorState] = useState<{ title: string; description: string } | null>(null);
  const [result, setResult] = useState<MessageVerifyResult | null>(null);
  const [ocrMetadata, setOcrMetadata] = useState<OcrExtractionMetadata | null>(null);

  useEffect(() => {
    let active = true;
    async function loadOcrStatus() {
      setOcrStatusLoading(true);
      setOcrStatusError(null);
      try {
        const res = await fetch("/api/verify/ocr-status", { cache: "no-store" });
        const body = (await res.json()) as Partial<ApiEnvelope<OcrCapabilityStatus>>;
        if (!active) return;
        if (res.ok && body.success === true && body.data) {
          setOcrStatus(body.data);
        } else {
          setOcrStatusError(
            (body.success === false ? body.error?.message : undefined) ||
              copy.verifyErrorOcrStatusFailed,
          );
        }
      } catch {
        if (active) {
          setOcrStatusError(copy.verifyErrorOcrStatusUnreachable);
        }
      } finally {
        if (active) setOcrStatusLoading(false);
      }
    }
    void loadOcrStatus();
    return () => {
      active = false;
    };
  }, [copy.verifyErrorOcrStatusFailed, copy.verifyErrorOcrStatusUnreachable]);

  async function handleTextSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = message.trim();
    setErrorState(null);
    setResult(null);
    setOcrMetadata(null);
    setShowRawOcr(false);

    if (trimmed.length < 10) {
      setErrorState({
        title: copy.verifyTitle,
        description: copy.verifyMessagePlaceholder,
      });
      return;
    }

    setLoading(true);
    try {
      const res = await fetch("/api/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({
          message: trimmed,
          channel,
          language: toVerifyApiLanguage(lang),
        }),
      });
      const body = (await res.json()) as Partial<ApiEnvelope<MessageVerifyResult>>;
      if (res.ok && body.success === true && body.data) {
        setResult(body.data);
        return;
      }
      setErrorState({
        title: `HTTP ${res.status}`,
        description:
          (body.success === false ? body.error?.message : undefined) ||
          copy.verifyErrorMessageFailed,
      });
    } catch {
      setErrorState({
        title: copy.verifyErrorNetworkTitle,
        description: copy.verifyErrorMessageUnreachable,
      });
    } finally {
      setLoading(false);
    }
  }

  function handleFileChange(e: ChangeEvent<HTMLInputElement>) {
    setErrorState(null);
    const file = e.target.files?.[0] ?? null;
    if (!file) {
      setSelectedFile(null);
      return;
    }
    const maxBytes = ocrStatus?.max_upload_bytes ?? DEFAULT_MAX_SCREENSHOT_BYTES;
    const validation = validateScreenshotFileClient(file, maxBytes);
    if (!validation.ok) {
      setSelectedFile(null);
      setErrorState({
        title: copy.verifyTabScreenshot,
        description: validation.reason,
      });
      return;
    }
    setSelectedFile(file);
  }

  async function handleScreenshotSubmit(e: FormEvent) {
    e.preventDefault();
    setErrorState(null);
    setResult(null);
    setOcrMetadata(null);
    setShowRawOcr(false);

    if (!selectedFile) {
      setErrorState({
        title: copy.verifyTabScreenshot,
        description: copy.verifyOcrUploadLabel,
      });
      return;
    }

    const maxBytes = ocrStatus?.max_upload_bytes ?? DEFAULT_MAX_SCREENSHOT_BYTES;
    const validation = validateScreenshotFileClient(selectedFile, maxBytes);
    if (!validation.ok) {
      setErrorState({
        title: copy.verifyTabScreenshot,
        description: validation.reason,
      });
      return;
    }

    setLoading(true);
    try {
      const dataUrl = await readFileAsBase64(selectedFile, copy.verifyErrorFileRead);
      const res = await fetch("/api/verify/screenshot", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({
          image_base64: dataUrl,
          filename: selectedFile.name,
          content_type: selectedFile.type || undefined,
          language: toVerifyApiLanguage(lang),
        }),
      });
      const body = (await res.json()) as Partial<ApiEnvelope<ScreenshotVerifyResult>>;
      if (res.ok && body.success === true && body.data) {
        setOcrMetadata(body.data.ocr);
        setResult(body.data.verification);
        return;
      }
      setErrorState({
        title: `HTTP ${res.status}`,
        description:
          (body.success === false ? body.error?.message : undefined) ||
          copy.verifyErrorScreenshotFailed,
      });
    } catch {
      setErrorState({
        title: copy.verifyErrorNetworkTitle,
        description: copy.verifyErrorScreenshotUnreachable,
      });
    } finally {
      setLoading(false);
    }
  }

  const riskScore = typeof result?.risk_score === "number" ? result.risk_score : null;
  const riskTheme = getRiskScoreTheme(riskScore ?? 0);
  const highlightSegments = result?.analyzed_text
    ? buildHighlightedTextSegments(result.analyzed_text, result.highlight_spans)
    : [];
  const maxMbLabel = ((ocrStatus?.max_upload_bytes ?? DEFAULT_MAX_SCREENSHOT_BYTES) / (1024 * 1024)).toFixed(1);
  const showOcrLangPackWarning =
    ocrStatus?.available === true && !hasNonEnglishOcrPack(ocrStatus.supported_languages, lang);

  return (
    <div className="min-w-0 space-y-6">
      <section className="surface-card min-w-0 rounded-2xl p-4 sm:p-6">
        <div
          role="tablist"
          aria-label={copy.verifyTitle}
          className="mb-4 grid grid-cols-1 gap-2 rounded-xl border border-slate-200 bg-slate-100/80 p-1 sm:grid-cols-2"
        >
          <button
            type="button"
            role="tab"
            id="verify-tab-text"
            aria-selected={mode === "text"}
            onClick={() => {
              setMode("text");
              setErrorState(null);
            }}
            className={`min-h-[44px] rounded-lg px-4 py-2 text-sm font-semibold transition-colors ${
              mode === "text"
                ? "bg-white text-[#0f2744] shadow-xs"
                : "text-slate-600 hover:text-[#0f2744]"
            }`}
          >
            {copy.verifyTabText}
          </button>
          <button
            type="button"
            role="tab"
            id="verify-tab-screenshot"
            aria-selected={mode === "screenshot"}
            onClick={() => {
              setMode("screenshot");
              setErrorState(null);
            }}
            className={`min-h-[44px] rounded-lg px-4 py-2 text-sm font-semibold transition-colors ${
              mode === "screenshot"
                ? "bg-white text-[#0f2744] shadow-xs"
                : "text-slate-600 hover:text-[#0f2744]"
            }`}
          >
            {copy.verifyTabScreenshot}
          </button>
        </div>

        {mode === "text" ? (
          <div role="tabpanel" aria-labelledby="verify-tab-text">
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
              <span className="font-semibold text-slate-700">{copy.verifySampleLabel}</span>
              <button
                type="button"
                onClick={() => setMessage(samples.genuine)}
                className="min-h-[38px] rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 font-medium text-emerald-900 transition-colors hover:bg-emerald-100"
              >
                {copy.verifySampleGenuine}
              </button>
              <button
                type="button"
                onClick={() => setMessage(samples.misleading)}
                className="min-h-[38px] rounded-full border border-amber-200 bg-amber-50 px-3 py-1 font-medium text-amber-950 transition-colors hover:bg-amber-100"
              >
                {copy.verifySampleMisleading}
              </button>
              <button
                type="button"
                onClick={() => setMessage(samples.scam)}
                className="min-h-[38px] rounded-full border border-rose-200 bg-rose-50 px-3 py-1 font-medium text-rose-900 transition-colors hover:bg-rose-100"
              >
                {copy.verifySampleScam}
              </button>
            </div>

            <form onSubmit={handleTextSubmit} aria-busy={loading} className="mt-4 space-y-4">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <label
                    htmlFor="verify-message-text"
                    className="block text-sm font-semibold text-[#0f2744]"
                  >
                    {copy.verifyMessageLabel}
                  </label>
                  <span className="text-xs font-medium text-slate-400">
                    {message.trim().length}/4000
                  </span>
                </div>
                <textarea
                  id="verify-message-text"
                  rows={5}
                  required
                  minLength={10}
                  maxLength={4000}
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  placeholder={copy.verifyMessagePlaceholder}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 bg-slate-50/70 px-3.5 py-3 text-sm text-slate-900 placeholder:text-slate-400 transition-colors focus:border-[#1d4ed8] focus:bg-white"
                />
              </div>

              <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
                <div className="w-full sm:w-64">
                  <label
                    htmlFor="verify-channel"
                    className="block text-xs font-semibold text-slate-700"
                  >
                    {copy.verifyChannelLabel}
                  </label>
                  <select
                    id="verify-channel"
                    value={channel}
                    onChange={(e) => setChannel(e.target.value as MessageChannel)}
                    className="mt-1.5 min-h-[44px] w-full rounded-lg border border-slate-300 bg-slate-50/70 px-3 py-2 text-sm text-slate-900 transition-colors focus:border-[#1d4ed8] focus:bg-white"
                  >
                    <option value="WHATSAPP">{copy.verifyChannelWhatsapp}</option>
                    <option value="TELEGRAM">{copy.verifyChannelTelegram}</option>
                    <option value="OCR_TEXT">{copy.verifyChannelOcr}</option>
                    <option value="WEB_PASTE">{copy.verifyChannelWebPaste}</option>
                    <option value="OTHER">{copy.verifyChannelOther}</option>
                  </select>
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    type="submit"
                    disabled={loading}
                    className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-lg bg-[#1d4ed8] px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {loading ? copy.verifyCheckingBtn : copy.verifySubmitBtn}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setMessage("");
                      setErrorState(null);
                      setResult(null);
                      setOcrMetadata(null);
                      setShowRawOcr(false);
                    }}
                    disabled={loading}
                    className="min-h-[44px] rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
                  >
                    {copy.resetBtn}
                  </button>
                </div>
              </div>
            </form>
          </div>
        ) : (
          <div role="tabpanel" aria-labelledby="verify-tab-screenshot" className="space-y-4">
            <div className="rounded-xl border border-slate-200 bg-slate-50/80 p-3.5 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-[#0f2744]">{copy.verifyOcrStatusTitle}</span>
                {ocrStatusLoading ? (
                  <span className="text-slate-500">{copy.verifyOcrLoading}</span>
                ) : ocrStatus?.available ? (
                  <span className="rounded-full border border-emerald-300 bg-emerald-50 px-2.5 py-0.5 font-semibold text-emerald-900">
                    {copy.verifyOcrReady}: {ocrStatus.engine}
                  </span>
                ) : (
                  <span className="rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 font-semibold text-amber-950">
                    {copy.verifyOcrUnavailable}
                  </span>
                )}
              </div>
              {ocrStatus ? (
                <p className="mt-1.5 break-words text-slate-600">
                  {copy.verifyFormatsLabel}: {ocrStatus.supported_formats.join(", ")} ·{" "}
                  {copy.verifyMaxSizeLabel}: {maxMbLabel} MB
                  {ocrStatus.supported_languages.length > 0
                    ? ` · ${copy.verifyLanguagesLabel}: ${ocrStatus.supported_languages.join(", ")}`
                    : ""}
                </p>
              ) : null}
              {ocrStatus?.setup_hint ? (
                <p className="mt-1.5 text-amber-900">{ocrStatus.setup_hint}</p>
              ) : null}
              {ocrStatusError ? <p className="mt-1.5 text-rose-800">{ocrStatusError}</p> : null}
            </div>

            {showOcrLangPackWarning ? (
              <div
                role="status"
                className="rounded-xl border border-amber-200 bg-amber-50/90 p-3.5 text-xs leading-relaxed text-amber-950"
              >
                {copy.verifyOcrLangWarning}
              </div>
            ) : null}

            <form onSubmit={handleScreenshotSubmit} aria-busy={loading} className="space-y-4">
              <div>
                <label
                  htmlFor="verify-screenshot-input"
                  className="block text-sm font-semibold text-[#0f2744]"
                >
                  {copy.verifyOcrUploadLabel}
                </label>
                <p className="mt-1 text-xs leading-relaxed text-slate-600">
                  {copy.verifyOcrUploadHint}
                </p>
                <input
                  id="verify-screenshot-input"
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  onChange={handleFileChange}
                  className="mt-2.5 block w-full min-w-0 cursor-pointer rounded-xl border border-dashed border-slate-300 bg-slate-50/60 p-3 text-xs text-slate-700 file:mr-3 file:min-h-[38px] file:cursor-pointer file:rounded-lg file:border-0 file:bg-[#0f2744] file:px-3.5 file:py-2 file:text-xs file:font-semibold file:text-white hover:file:bg-slate-800"
                />
                {selectedFile ? (
                  <p className="mt-2 break-all text-xs font-medium text-slate-700">
                    {selectedFile.name} ({(selectedFile.size / 1024).toFixed(1)} KB)
                  </p>
                ) : null}
              </div>

              <div className="flex flex-wrap gap-2">
                <button
                  type="submit"
                  disabled={loading || !selectedFile || ocrStatus?.available === false}
                  className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-lg bg-[#1d4ed8] px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {loading ? copy.verifyOcrScanningBtn : copy.verifyOcrSubmitBtn}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedFile(null);
                    setErrorState(null);
                    setResult(null);
                    setOcrMetadata(null);
                    setShowRawOcr(false);
                  }}
                  disabled={loading}
                  className="min-h-[44px] rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
                >
                  {copy.resetBtn}
                </button>
              </div>
            </form>
          </div>
        )}

        {loading ? (
          <div
            role="status"
            aria-live="polite"
            className="mt-4 rounded-xl border border-blue-200 bg-blue-50/90 p-3.5 text-xs font-medium text-[#0f2744]"
          >
            {mode === "screenshot" ? copy.verifyProcessingOcr : copy.verifyProcessingText}
          </div>
        ) : null}

        {errorState ? (
          <div className="mt-4">
            <StateBanner tone="error" title={errorState.title} description={errorState.description} />
          </div>
        ) : null}
      </section>

      {result ? (
        <section
          aria-live="polite"
          aria-labelledby="verify-verdict-heading"
          className="surface-card animate-fade-in min-w-0 space-y-5 rounded-2xl p-4 sm:p-6"
        >
          <div
            className={`flex flex-wrap items-start justify-between gap-3 rounded-xl border p-4 ${VERDICT_THEMES[result.verdict].banner}`}
          >
            <div className="flex min-w-0 items-start gap-3">
              <span
                className={`mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${VERDICT_THEMES[result.verdict].iconWrap}`}
              >
                <VerdictIcon verdict={result.verdict} />
              </span>
              <div className="min-w-0">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  {copy.verifyVerdictHeading}
                </p>
                <h2
                  id="verify-verdict-heading"
                  className="mt-0.5 break-words text-lg font-bold text-[#0f2744] sm:text-xl"
                >
                  {copy.verdicts[result.verdict]}
                </h2>
              </div>
            </div>
            <span
              className={`rounded-full border px-3 py-1 text-xs font-bold tracking-wide shadow-xs ${VERDICT_THEMES[result.verdict].badge}`}
            >
              {result.verdict}
            </span>
          </div>

          {result.verdict === "UNKNOWN_NEEDS_REVIEW" ? (
            <div
              role="alert"
              className="rounded-xl border-2 border-slate-400 bg-slate-100 p-4 text-xs text-slate-900"
            >
              <p className="text-sm font-bold text-[#0f2744]">{copy.verifyUnknownAlertTitle}</p>
              <p className="mt-1 leading-relaxed text-slate-700">{copy.verifyUnknownAlertBody}</p>
            </div>
          ) : null}

          <p className="break-words text-sm leading-relaxed text-slate-800">{result.summary}</p>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {riskScore !== null ? (
              <div className="min-w-0 rounded-xl border border-slate-200 bg-slate-50/80 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-[#0f2744]">
                    {copy.verifyRiskScoreTitle}
                  </span>
                  <span
                    className={`rounded-full border px-2.5 py-0.5 text-xs font-bold ${riskTheme.badgeClass}`}
                  >
                    {riskScore}/100
                  </span>
                </div>
                <div
                  role="meter"
                  aria-valuenow={riskScore}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-label={copy.verifyRiskScoreTitle}
                  className="mt-2.5 h-2.5 w-full overflow-hidden rounded-full bg-slate-200"
                >
                  <div
                    className={`h-full rounded-full transition-all ${riskTheme.barClass}`}
                    style={{ width: `${Math.min(100, Math.max(0, riskScore))}%` }}
                  />
                </div>
                <p className="mt-2 text-[11px] leading-relaxed text-slate-600">
                  {copy.verifyRiskScoreNote}
                </p>

                {result.risk_breakdown ? (
                  <div className="mt-3 border-t border-slate-200 pt-2.5">
                    <p className="text-[11px] font-semibold text-slate-700">
                      {copy.verifyRiskBreakdownTitle}
                    </p>
                    <dl className="mt-1.5 grid grid-cols-2 gap-x-3 gap-y-1 text-[11px] text-slate-700">
                      <div className="flex justify-between gap-1">
                        <dt>{copy.verifyUrlRisk}</dt>
                        <dd className="font-semibold">{result.risk_breakdown.url_risk}</dd>
                      </div>
                      <div className="flex justify-between gap-1">
                        <dt>{copy.verifyPhraseRisk}</dt>
                        <dd className="font-semibold">{result.risk_breakdown.phrase_risk}</dd>
                      </div>
                      <div className="flex justify-between gap-1">
                        <dt>{copy.verifyClaimRisk}</dt>
                        <dd className="font-semibold">{result.risk_breakdown.claim_risk}</dd>
                      </div>
                      <div className="flex justify-between gap-1">
                        <dt>{copy.verifyClassifierRisk}</dt>
                        <dd className="font-semibold">{result.risk_breakdown.classifier_risk}</dd>
                      </div>
                    </dl>
                  </div>
                ) : null}
              </div>
            ) : null}

            <div className="min-w-0 rounded-xl border border-slate-200 bg-slate-50/80 p-4 text-xs">
              {result.confidence_level ? (
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-[#0f2744]">{copy.verifyConfidenceLabel}</span>
                  <span className="rounded-full border border-blue-200 bg-blue-50 px-2.5 py-0.5 font-bold text-[#0f2744]">
                    {result.confidence_level}
                  </span>
                </div>
              ) : null}
              {result.confidence_reason ? (
                <p className="mt-1.5 leading-relaxed text-slate-700">{result.confidence_reason}</p>
              ) : null}
              <div className="mt-3 border-t border-slate-200 pt-2.5">
                <p className="font-semibold text-[#0f2744]">{copy.verifyBasisTitle}</p>
                <p className="mt-1 leading-relaxed text-slate-600">{result.basis_note}</p>
              </div>
            </div>
          </div>

          <VoiceSpeechControls
            key={`${result.verdict}-${result.highlighted_terms.length}-${riskScore ?? "na"}-${lang}`}
            lang={lang}
            buildScript={(voiceLang) => buildVerificationSpeechScript(result, voiceLang)}
          />

          {ocrMetadata ? (
            <div className="min-w-0 rounded-xl border border-indigo-200 bg-indigo-50/50 p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-bold text-[#0f2744]">{copy.verifyOcrExtractedTitle}</h3>
                <span className="rounded-md bg-white px-2 py-0.5 font-mono text-[11px] text-slate-700 shadow-xs">
                  {ocrMetadata.engine} · {ocrMetadata.image_width}×{ocrMetadata.image_height}
                  {typeof ocrMetadata.ocr_duration_ms === "number" && ocrMetadata.ocr_duration_ms > 0
                    ? ` · ${Math.round(ocrMetadata.ocr_duration_ms)} ms`
                    : ""}
                </span>
              </div>
              <p className="mt-1 text-[11px] text-slate-600">{copy.verifyOcrPrivacyNote}</p>
              {ocrMetadata.warnings.length > 0 ? (
                <ul className="mt-2 space-y-1 rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-amber-950">
                  {ocrMetadata.warnings.map((w, i) => (
                    <li key={`${w}-${i}`}>{w}</li>
                  ))}
                </ul>
              ) : null}
              <p className="mt-2.5 whitespace-pre-wrap break-words rounded-lg border border-slate-200 bg-white p-3 font-mono text-[11px] leading-relaxed text-slate-800">
                {ocrMetadata.normalized_ocr_text}
              </p>
              <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-600">
                <span>
                  {copy.verifyChromeRemovedLabel}: {ocrMetadata.removed_chrome_lines.length}
                  {ocrMetadata.repairs_applied.length > 0
                    ? ` · ${copy.verifyRepairsLabel}: ${ocrMetadata.repairs_applied.join(", ")}`
                    : ""}
                </span>
                <button
                  type="button"
                  onClick={() => setShowRawOcr((prev) => !prev)}
                  className="min-h-[36px] rounded-md border border-slate-300 bg-white px-2.5 py-1 font-semibold text-[#0f2744] hover:bg-slate-50"
                >
                  {showRawOcr ? copy.verifyOcrHideRaw : copy.verifyOcrShowRaw}
                </button>
              </div>
              {showRawOcr ? (
                <p className="mt-2 whitespace-pre-wrap break-words rounded-lg border border-slate-200 bg-slate-100 p-3 font-mono text-[11px] leading-relaxed text-slate-700">
                  {ocrMetadata.raw_ocr_text}
                </p>
              ) : null}
            </div>
          ) : null}

          {highlightSegments.length > 0 ? (
            <div className="min-w-0 rounded-xl border border-slate-200 bg-white p-4">
              <h3 className="text-sm font-bold text-[#0f2744]">{copy.verifyAnalyzedTextTitle}</h3>
              <p className="mt-2 whitespace-pre-wrap break-words rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs leading-relaxed text-slate-800 sm:text-sm">
                {highlightSegments.map((seg, idx) =>
                  seg.span ? (
                    <mark
                      key={`${seg.span.code}-${seg.span.start}-${idx}`}
                      title={`${seg.span.severity}: ${seg.span.reason}`}
                      className={
                        seg.span.severity === "CRITICAL"
                          ? "rounded-sm bg-rose-200 px-1 py-0.5 font-semibold text-rose-950"
                          : "rounded-sm bg-amber-200 px-1 py-0.5 font-semibold text-amber-950"
                      }
                    >
                      {seg.text}
                    </mark>
                  ) : (
                    <span key={`plain-${idx}`}>{seg.text}</span>
                  ),
                )}
              </p>
            </div>
          ) : null}

          {result.highlighted_terms.length > 0 ? (
            <div className="rounded-xl border border-rose-200 bg-rose-50/80 p-4">
              <p className="text-xs font-semibold text-rose-900">{copy.verifyHighlightedTerms}</p>
              <div className="mt-2.5 flex flex-wrap gap-2">
                {result.highlighted_terms.map((term) => (
                  <mark
                    key={term}
                    className="break-all rounded-md border border-rose-300 bg-white px-2.5 py-1 text-xs font-semibold text-rose-900 shadow-xs"
                  >
                    {term}
                  </mark>
                ))}
              </div>
            </div>
          ) : null}

          {result.evidence_breakdown ? (
            <div className="min-w-0 rounded-xl border border-slate-200 bg-slate-50/70 p-4 text-xs">
              <h3 className="text-sm font-bold text-[#0f2744]">{copy.verifyEvidenceTitle}</h3>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                <div className="min-w-0 rounded-lg border border-emerald-200 bg-white p-3">
                  <p className="font-semibold text-emerald-900">
                    {copy.verifyDetectedEvidenceLabel}
                  </p>
                  <ul className="mt-1.5 list-inside list-disc space-y-1 text-slate-700">
                    {result.evidence_breakdown.detected_evidence.map((item, idx) => (
                      <li key={`det-${idx}`} className="break-words">
                        {item}
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="min-w-0 rounded-lg border border-blue-200 bg-white p-3">
                  <p className="font-semibold text-blue-900">{copy.verifyInferredRiskLabel}</p>
                  <ul className="mt-1.5 list-inside list-disc space-y-1 text-slate-700">
                    {result.evidence_breakdown.inferred_risk.map((item, idx) => (
                      <li key={`inf-${idx}`} className="break-words">
                        {item}
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="min-w-0 rounded-lg border border-amber-200 bg-white p-3">
                  <p className="font-semibold text-amber-950">
                    {copy.verifyMissingEvidenceLabel}
                  </p>
                  <ul className="mt-1.5 list-inside list-disc space-y-1 text-slate-700">
                    {result.evidence_breakdown.missing_evidence.map((item, idx) => (
                      <li key={`mis-${idx}`} className="break-words">
                        {item}
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="min-w-0 rounded-lg border border-slate-200 bg-white p-3">
                  <p className="font-semibold text-slate-800">{copy.verifyUncertaintyLabel}</p>
                  <ul className="mt-1.5 list-inside list-disc space-y-1 text-slate-700">
                    {result.evidence_breakdown.uncertainty_notes.map((item, idx) => (
                      <li key={`unc-${idx}`} className="break-words">
                        {item}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>

              {result.evidence_breakdown.score_interpretation ? (
                <p className="mt-3 rounded-lg border border-slate-200 bg-white px-3 py-2 leading-relaxed text-slate-600">
                  <span className="font-semibold text-[#0f2744]">
                    {copy.verifyScoreInterpretationLabel}:{" "}
                  </span>
                  {result.evidence_breakdown.score_interpretation}
                </p>
              ) : null}
            </div>
          ) : null}

          {result.claim_checks.length > 0 ? (
            <div className="min-w-0">
              <h3 className="text-sm font-bold text-[#0f2744]">
                {copy.verifyClaimChecksTitle} ({result.claim_checks.length})
              </h3>
              <ul className="mt-2.5 space-y-2 text-xs">
                {result.claim_checks.map((claim, idx) => (
                  <li
                    key={`${claim.claim_type}-${idx}`}
                    className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="break-words font-semibold text-[#0f2744]">
                        {claim.claimed_text}
                      </span>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[11px] font-bold ${CLAIM_STATUS_BADGE[claim.status]}`}
                      >
                        {claim.status}
                      </span>
                    </div>
                    <p className="mt-1 leading-relaxed text-slate-700">{claim.reason}</p>
                    {claim.expected_summary ? (
                      <p className="mt-1 text-[11px] text-slate-600">{claim.expected_summary}</p>
                    ) : null}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {result.urls.length > 0 ? (
            <div className="min-w-0">
              <h3 className="text-sm font-bold text-[#0f2744]">
                {copy.verifyAllUrlsTitle} ({result.urls.length})
              </h3>
              <ul className="mt-2.5 space-y-2 text-xs">
                {result.urls.map((u, idx) => (
                  <li
                    key={`${u.url}-${idx}`}
                    className="rounded-lg border border-slate-200 bg-slate-50/70 p-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="break-all font-mono font-semibold text-[#0f2744]">
                        {u.host || u.url}
                      </span>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[11px] font-bold ${URL_STATUS_BADGE[u.status]}`}
                      >
                        {u.status}
                      </span>
                    </div>
                    <p className="mt-1 break-words text-slate-600">{u.reason}</p>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {result.suspicious_urls.length > 0 ? (
            <div className="rounded-xl border border-amber-200 bg-amber-50/80 p-4 text-xs text-amber-950">
              <p className="font-semibold">{copy.verifySuspiciousUrls}</p>
              <ul className="mt-2 space-y-1.5">
                {result.suspicious_urls.map((u) => (
                  <li key={u.url} className="break-all rounded-md bg-white/70 px-2.5 py-1.5">
                    <span className="font-mono font-semibold">{u.host || u.url}</span> — {u.reason}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {result.matched_schemes.length > 0 ? (
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                {copy.navSchemes}
              </p>
              <div className="mt-2 flex flex-wrap gap-2">
                {result.matched_schemes.map((s) => (
                  <Link
                    key={s.slug}
                    href={withLang(`/schemes/${s.slug}`, lang)}
                    className="inline-flex min-h-[40px] max-w-full flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-[#0f2744] transition-colors hover:border-blue-300 hover:bg-blue-50/50"
                  >
                    <span className="break-words">{pickLocalized(s.name, lang).text}</span>
                    <VerificationBadge status={s.verification_status} lang={lang} />
                  </Link>
                ))}
              </div>
            </div>
          ) : null}

          {result.indicators.length > 0 ? (
            <div>
              <h3 className="text-sm font-bold text-[#0f2744]">
                {copy.verifyIndicatorsTitle} ({result.indicators.length})
              </h3>
              <ul className="mt-2.5 space-y-2 text-xs">
                {result.indicators.map((ind, idx) => {
                  const indTone =
                    ind.severity === "CRITICAL"
                      ? "border-l-4 border-l-rose-500 bg-rose-50/40"
                      : ind.severity === "WARNING"
                        ? "border-l-4 border-l-amber-400 bg-amber-50/40"
                        : "border-l-4 border-l-emerald-500 bg-emerald-50/40";
                  return (
                    <li
                      key={`${ind.code}-${idx}`}
                      className={`rounded-lg border border-slate-200 p-3.5 ${indTone}`}
                    >
                      <p className="break-words font-semibold text-[#0f2744]">
                        [{ind.severity}] {ind.title}
                      </p>
                      <p className="mt-1 break-words leading-relaxed text-slate-600">
                        {ind.detail}
                      </p>
                    </li>
                  );
                })}
              </ul>
            </div>
          ) : null}

          {result.classifier_assessment ? (
            <div className="rounded-xl border border-slate-200 bg-slate-50/80 p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-bold text-[#0f2744]">{copy.verifyClassifierTitle}</h3>
                <span className="font-mono text-[11px] text-slate-600">
                  {result.classifier_assessment.predicted_label} (
                  {(result.classifier_assessment.confidence * 100).toFixed(1)}% · n=
                  {result.classifier_assessment.train_sample_count})
                </span>
              </div>
              <div className="mt-2.5 space-y-1.5">
                {Object.entries(result.classifier_assessment.probabilities).map(([lbl, prob]) => (
                  <div key={lbl} className="flex items-center gap-2 text-[11px]">
                    <span className="w-28 shrink-0 font-mono text-slate-700">{lbl}</span>
                    <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-200">
                      <div
                        className="h-full rounded-full bg-[#1d4ed8]"
                        style={{ width: `${Math.round(prob * 100)}%` }}
                      />
                    </div>
                    <span className="w-10 shrink-0 text-right font-semibold text-slate-700">
                      {Math.round(prob * 100)}%
                    </span>
                  </div>
                ))}
              </div>
              {result.classifier_assessment.top_risk_terms.length > 0 ? (
                <p className="mt-2.5 break-words text-[11px] text-slate-600">
                  {copy.verifyTopRiskTermsLabel}:{" "}
                  {result.classifier_assessment.top_risk_terms.join(", ")}
                </p>
              ) : null}
              {result.classifier_assessment.calibration_note ? (
                <p className="mt-2 break-words text-[11px] leading-relaxed text-slate-500">
                  {result.classifier_assessment.model_name
                    ? `${result.classifier_assessment.model_name}: `
                    : ""}
                  {result.classifier_assessment.calibration_note}
                </p>
              ) : null}
            </div>
          ) : null}

          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-sm font-semibold text-[#0f2744]">
                {copy.verifyOfficialSourcesTitle}
              </h3>
              {result.official_sources.length > 0 ? (
                <span
                  className={`rounded-full border px-2 py-0.5 text-[11px] font-bold ${
                    result.matched_schemes.some((s) => s.verification_status === "PARTIALLY_VERIFIED")
                      ? "border-amber-300 bg-amber-50 text-amber-950"
                      : "border-emerald-300 bg-emerald-50 text-emerald-900"
                  }`}
                >
                  {result.matched_schemes.some((s) => s.verification_status === "PARTIALLY_VERIFIED")
                    ? "PARTIALLY_VERIFIED / NEEDS_REVIEW"
                    : "VERIFIED"}
                </span>
              ) : (
                <span className="rounded-full border border-slate-300 bg-slate-100 px-2 py-0.5 text-[11px] font-bold text-slate-800">
                  UNVERIFIED
                </span>
              )}
            </div>

            {result.official_sources.length > 0 ? (
              <>
                {result.matched_schemes.some((s) => s.verification_status === "PARTIALLY_VERIFIED") ? (
                  <p className="mt-2 rounded-lg border border-amber-200 bg-amber-50/70 p-2.5 text-xs text-amber-950">
                    {copy.verifySourcePartialNote}
                  </p>
                ) : null}
                <ul className="mt-2 space-y-2 text-xs">
                  {result.official_sources.map((src) => (
                    <li
                      key={src.source_key}
                      className="rounded-lg border border-slate-200 bg-slate-50/60 p-2.5"
                    >
                      <a
                        href={src.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex min-h-[32px] items-center gap-1 break-all font-semibold text-[#1d4ed8] hover:underline"
                      >
                        {src.title}
                        <ExternalLinkIcon className="h-3 w-3 shrink-0" />
                      </a>
                      <p className="mt-0.5 break-words text-[11px] text-slate-600">
                        {copy.verifySourceAuthorityLabel}: {src.authority} ·{" "}
                        {copy.verifySourceAccessedLabel}: {src.accessed_at}
                      </p>
                    </li>
                  ))}
                </ul>
              </>
            ) : (
              <p className="mt-2 rounded-lg border border-slate-300 bg-slate-50 p-3 text-xs leading-relaxed text-slate-700">
                {copy.verifyNoOfficialSourcesNote}
              </p>
            )}
          </div>

          <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600">
            <div className="flex items-start gap-2">
              <ShieldCheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-[#0f2744]" />
              <div className="min-w-0">
                <p className="font-semibold text-slate-800">{copy.verifyRecommendedActions}</p>
                <ul className="mt-1 list-inside list-disc space-y-0.5">
                  {result.recommended_actions.map((act) => (
                    <li key={act} className="break-words">
                      {act}
                    </li>
                  ))}
                </ul>
                <p className="mt-2 break-words text-slate-500">{result.disclaimer}</p>
              </div>
            </div>
          </div>
        </section>
      ) : null}
    </div>
  );
}
