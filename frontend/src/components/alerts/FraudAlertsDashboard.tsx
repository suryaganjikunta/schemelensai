"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { useLanguage } from "@/components/i18n/LanguageProvider";
import { AlertTriangleIcon, ShieldCheckIcon } from "@/components/ui/Icons";
import { StateBanner } from "@/components/ui/StateBanner";
import { VoiceSpeechControls } from "@/components/ui/VoiceSpeechControls";
import { toVerifyApiLanguage, UI_COPY } from "@/lib/i18n";
import { buildFraudAlertsSpeechScript } from "@/lib/speechTts";
import type { ApiEnvelope, FraudAlertTrends, MessageChannel } from "@/types/api";

export function FraudAlertsDashboard() {
  const { lang } = useLanguage();
  const copy = UI_COPY[lang];

  const [trends, setTrends] = useState<FraudAlertTrends | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [message, setMessage] = useState("");
  const [channel, setChannel] = useState<MessageChannel>("WHATSAPP");
  const [submitting, setSubmitting] = useState(false);
  const [submitNotice, setSubmitNotice] = useState<{ tone: "info" | "error"; title: string; body: string } | null>(null);

  const loadTrends = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await fetch("/api/fraud-alerts/trends", { cache: "no-store" });
      const body = (await res.json()) as Partial<ApiEnvelope<FraudAlertTrends>>;
      if (!res.ok || body.success !== true || !body.data) {
        setErrorMsg(
          body.success === false && body.error?.message
            ? body.error.message
            : copy.alertsLoadError,
        );
      } else {
        setTrends(body.data);
      }
    } catch {
      setErrorMsg(copy.alertsNetworkErrorBody);
    } finally {
      setLoading(false);
    }
  }, [copy.alertsLoadError, copy.alertsNetworkErrorBody]);

  useEffect(() => {
    let active = true;
    const init = async () => {
      try {
        const res = await fetch("/api/fraud-alerts/trends", { cache: "no-store" });
        const body = (await res.json()) as Partial<ApiEnvelope<FraudAlertTrends>>;
        if (!active) return;
        if (!res.ok || body.success !== true || !body.data) {
          setErrorMsg(
            body.success === false && body.error?.message
              ? body.error.message
              : copy.alertsLoadError,
          );
        } else {
          setTrends(body.data);
        }
      } catch {
        if (active) setErrorMsg(copy.alertsNetworkErrorBody);
      } finally {
        if (active) setLoading(false);
      }
    };
    void init();
    return () => {
      active = false;
    };
  }, [copy.alertsLoadError, copy.alertsNetworkErrorBody]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (message.trim().length < 10) {
      setSubmitNotice({
        tone: "error",
        title: copy.alertsTooShortTitle,
        body: copy.alertsTooShortBody,
      });
      return;
    }
    setSubmitting(true);
    setSubmitNotice(null);
    try {
      const res = await fetch("/api/fraud-alerts/report", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: message.trim(),
          channel,
          language: toVerifyApiLanguage(lang),
        }),
        cache: "no-store",
      });
      const body = (await res.json()) as Partial<
        ApiEnvelope<{
          privacy_notice: string;
          verification_summary: { verdict: string; risk_score: number };
        }>
      >;
      if (!res.ok || body.success !== true || !body.data) {
        setSubmitNotice({
          tone: "error",
          title: copy.alertsSubmitFailedTitle,
          body: body.success === false && body.error?.message ? body.error.message : copy.alertsSubmitFailedTitle,
        });
      } else {
        setSubmitNotice({
          tone: "info",
          title: `${body.data.verification_summary.verdict} · ${body.data.verification_summary.risk_score}/100`,
          body: body.data.privacy_notice,
        });
        setMessage("");
        await loadTrends();
      }
    } catch {
      setSubmitNotice({
        tone: "error",
        title: copy.alertsNetworkErrorTitle,
        body: copy.alertsNetworkErrorBody,
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      {loading ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-24 animate-pulse rounded-xl bg-slate-100" />
          ))}
        </div>
      ) : errorMsg ? (
        <StateBanner tone="error" title={copy.statusUnavailable} description={errorMsg} />
      ) : trends ? (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="min-w-0 rounded-xl border border-rose-200 bg-rose-50/70 p-4">
              <p className="break-words text-xs font-medium text-rose-900">{copy.alertsConfirmedLabel}</p>
              <p className="mt-1 text-2xl font-bold text-rose-950">{trends.confirmed_scam_count}</p>
            </div>
            <div className="min-w-0 rounded-xl border border-amber-200 bg-amber-50/70 p-4">
              <p className="break-words text-xs font-medium text-amber-900">{copy.alertsPendingLabel}</p>
              <p className="mt-1 text-2xl font-bold text-amber-950">{trends.pending_review_count}</p>
            </div>
            <div className="min-w-0 rounded-xl border border-sky-200 bg-sky-50/70 p-4">
              <p className="break-words text-xs font-medium text-sky-900">{copy.alertsNeedsInfoLabel}</p>
              <p className="mt-1 text-2xl font-bold text-sky-950">{trends.needs_info_count}</p>
            </div>
            <div className="min-w-0 rounded-xl border border-slate-200 bg-slate-50 p-4">
              <p className="break-words text-xs font-medium text-slate-600">{copy.alertsDismissedLabel}</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">{trends.dismissed_count}</p>
            </div>
          </div>

          <section aria-label={copy.alertsSpeakTitle}>
            <VoiceSpeechControls
              lang={lang}
              buildScript={(voiceLang) => buildFraudAlertsSpeechScript(trends, voiceLang)}
            />
          </section>

          <StateBanner tone="warning" title={copy.r2EvalHonestyTitle} description={trends.honesty_note} />

          <div className="grid gap-5 md:grid-cols-2">
            <section className="min-w-0 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h2 className="flex items-center gap-2 text-sm font-bold text-[#0f2744]">
                <AlertTriangleIcon className="h-4 w-4 shrink-0 text-rose-600" />
                {copy.alertsDomainsTitle}
              </h2>
              {trends.top_suspicious_domains.length === 0 ? (
                <p className="mt-3 text-xs text-slate-500">{copy.alertsNoDomainsText}</p>
              ) : (
                <ul className="mt-3 space-y-2 text-xs">
                  {trends.top_suspicious_domains.map((item) => (
                    <li
                      key={item.domain}
                      className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-2"
                    >
                      <span className="truncate font-mono font-semibold text-rose-800">{item.domain}</span>
                      <span className="shrink-0 rounded-full bg-rose-100 px-2 py-0.5 font-bold text-rose-900">
                        {item.count}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="min-w-0 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h2 className="flex items-center gap-2 text-sm font-bold text-[#0f2744]">
                <ShieldCheckIcon className="h-4 w-4 text-[#1d4ed8]" />
                {copy.alertsPatternsTitle}
              </h2>
              {trends.top_scam_patterns.length === 0 ? (
                <p className="mt-3 text-xs text-slate-500">{copy.alertsNoPatternsText}</p>
              ) : (
                <ul className="mt-3 space-y-2 text-xs">
                  {trends.top_scam_patterns.map((item) => (
                    <li
                      key={item.pattern}
                      className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-2"
                    >
                      <span className="truncate font-mono text-slate-800">{item.pattern}</span>
                      <span className="shrink-0 rounded-full bg-blue-100 px-2 py-0.5 font-bold text-[#0f2744]">
                        {item.count}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>

          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <h2 className="text-sm font-bold text-[#0f2744]">{copy.alertsConfirmedLabel}</h2>
            {trends.confirmed_alerts.length === 0 ? (
              <p className="mt-2 text-xs text-slate-600">{copy.alertsEmptyConfirmed}</p>
            ) : (
              <div className="mt-3 space-y-3">
                {trends.confirmed_alerts.map((alert) => (
                  <article key={alert.id} className="rounded-xl border border-rose-200 bg-rose-50/40 p-3.5 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-bold text-rose-900">
                        CONFIRMED_SCAM · Risk {alert.risk_score}/100
                      </span>
                      <span className="text-[11px] text-slate-500">{alert.channel}</span>
                    </div>
                    <p className="mt-1.5 break-words text-slate-800">{alert.redacted_excerpt}</p>
                  </article>
                ))}
              </div>
            )}
          </section>
        </>
      ) : null}

      {/* Anonymous Suspicious Message Reporting Form */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="text-base font-bold text-[#0f2744]">{copy.alertsReportTitle}</h2>
        <form onSubmit={handleSubmit} className="mt-3 space-y-3">
          <div className="max-w-xs">
            <label className="block text-xs font-medium text-slate-700">
              {copy.alertsChannelLabel}
              <select
                value={channel}
                onChange={(e) => setChannel(e.target.value as MessageChannel)}
                className="mt-1 block min-h-[40px] w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              >
                <option value="WHATSAPP">{copy.verifyChannelWhatsapp}</option>
                <option value="TELEGRAM">{copy.verifyChannelTelegram}</option>
                <option value="WEB_PASTE">{copy.verifyChannelWebPaste}</option>
                <option value="OTHER">{copy.verifyChannelOther}</option>
              </select>
            </label>
          </div>
          <textarea
            rows={4}
            required
            minLength={10}
            maxLength={4000}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder={copy.verifyMessagePlaceholder}
            className="block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          />
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex min-h-[40px] items-center rounded-lg bg-[#0f2744] px-4 text-sm font-semibold text-white hover:bg-[#1d4ed8] disabled:opacity-60"
          >
            {submitting ? copy.verifyCheckingBtn : copy.alertsReportBtn}
          </button>
          {submitNotice ? (
            <StateBanner
              tone={submitNotice.tone}
              title={submitNotice.title}
              description={submitNotice.body}
            />
          ) : null}
        </form>
      </section>
    </div>
  );
}
