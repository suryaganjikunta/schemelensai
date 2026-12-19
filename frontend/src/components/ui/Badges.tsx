import {
  AlertTriangleIcon,
  CheckCircleIcon,
  ClockIcon,
  HelpCircleIcon,
  ShieldCheckIcon,
  XCircleIcon,
} from "@/components/ui/Icons";
import { UI_COPY } from "@/lib/i18n";
import type {
  EligibilityOutcome,
  GovernmentLevel,
  Language,
  ReviewStatus,
  RuleEvaluationStatus,
  VerificationStatus,
} from "@/types/api";

const VERIFICATION_STYLES: Record<VerificationStatus, { labels: Record<Language, string>; classes: string }> = {
  VERIFIED: {
    labels: { en: "Verified", te: "ధృవీకరించబడింది", hi: "सत्यापित" },
    classes: "border-emerald-200 bg-emerald-50 text-emerald-800",
  },
  PARTIALLY_VERIFIED: {
    labels: { en: "Partially Verified", te: "పాక్షికంగా ధృవీకరించబడింది", hi: "आंशिक रूप से सत्यापित" },
    classes: "border-amber-200 bg-amber-50 text-amber-900",
  },
  UNVERIFIED: {
    labels: { en: "Unverified", te: "ధృవీకరించబడలేదు", hi: "असत्यापित" },
    classes: "border-slate-300 bg-slate-100 text-slate-800",
  },
  OUTDATED: {
    labels: { en: "Outdated", te: "కాలం చెల్లినది", hi: "पुराना" },
    classes: "border-rose-200 bg-rose-50 text-rose-800",
  },
};

export function VerificationBadge({
  status,
  lang = "en",
}: {
  status: VerificationStatus;
  lang?: Language;
}) {
  const cfg = VERIFICATION_STYLES[status];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${cfg.classes}`}
    >
      {status === "VERIFIED" ? (
        <ShieldCheckIcon className="h-3.5 w-3.5" />
      ) : status === "PARTIALLY_VERIFIED" ? (
        <AlertTriangleIcon className="h-3.5 w-3.5" />
      ) : status === "OUTDATED" ? (
        <ClockIcon className="h-3.5 w-3.5" />
      ) : (
        <HelpCircleIcon className="h-3.5 w-3.5" />
      )}
      {cfg.labels[lang]}
    </span>
  );
}

const REVIEW_STYLES: Record<ReviewStatus, { labels: Record<Language, string>; classes: string }> = {
  VERIFIED: {
    labels: { en: "Verified Rule", te: "ధృవీకరించిన నియమం", hi: "सत्यापित नियम" },
    classes: "border-emerald-200 bg-emerald-50 text-emerald-800",
  },
  NEEDS_REVIEW: {
    labels: { en: "Needs Review", te: "సమీక్ష అవసరం", hi: "समीक्षा आवश्यक" },
    classes: "border-amber-200 bg-amber-50 text-amber-900",
  },
  OUTDATED: {
    labels: { en: "Outdated", te: "కాలం చెల్లినది", hi: "पुराना" },
    classes: "border-rose-200 bg-rose-50 text-rose-800",
  },
};

export function ReviewStatusBadge({ status, lang = "en" }: { status: ReviewStatus; lang?: Language }) {
  const cfg = REVIEW_STYLES[status];
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium ${cfg.classes}`}
    >
      {cfg.labels[lang]}
    </span>
  );
}

const LEVEL_LABELS: Record<Language, { central: string; state: string }> = {
  en: { central: "Central Scheme", state: "State Scheme" },
  te: { central: "కేంద్ర పథకం", state: "రాష్ట్ర పథకం" },
  hi: { central: "केंद्रीय योजना", state: "राज्य योजना" },
};

export function GovernmentLevelBadge({
  level,
  stateCode,
  lang = "en",
}: {
  level: GovernmentLevel;
  stateCode: string | null;
  lang?: Language;
}) {
  const isCentral = level === "CENTRAL";
  const labels = LEVEL_LABELS[lang];
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${
        isCentral
          ? "border-slate-300 bg-slate-100 text-slate-800"
          : "border-blue-200 bg-blue-50 text-blue-900"
      }`}
    >
      {isCentral ? labels.central : `${labels.state}${stateCode ? ` · ${stateCode}` : ""}`}
    </span>
  );
}

const OUTCOME_CLASSES: Record<EligibilityOutcome, string> = {
  ELIGIBLE: "border-emerald-300 bg-emerald-50 text-emerald-900",
  POTENTIALLY_ELIGIBLE: "border-amber-300 bg-amber-50 text-amber-950",
  NOT_ELIGIBLE: "border-rose-300 bg-rose-50 text-rose-900",
  INSUFFICIENT_INFORMATION: "border-sky-300 bg-sky-50 text-sky-900",
  MANUAL_REVIEW: "border-slate-300 bg-slate-100 text-slate-900",
};

export function OutcomeBadge({
  outcome,
  lang = "en",
}: {
  outcome: EligibilityOutcome;
  lang?: Language;
}) {
  const label = UI_COPY[lang].outcomes[outcome];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1 text-sm font-semibold shadow-xs ${OUTCOME_CLASSES[outcome]}`}
    >
      {outcome === "ELIGIBLE" ? (
        <CheckCircleIcon className="h-4 w-4" />
      ) : outcome === "NOT_ELIGIBLE" ? (
        <XCircleIcon className="h-4 w-4" />
      ) : outcome === "POTENTIALLY_ELIGIBLE" ? (
        <AlertTriangleIcon className="h-4 w-4" />
      ) : (
        <HelpCircleIcon className="h-4 w-4" />
      )}
      {label}
    </span>
  );
}

const RULE_EVAL_STYLES: Record<RuleEvaluationStatus, { labels: Record<Language, string>; classes: string }> = {
  PASSED: {
    labels: { en: "Passed", te: "అర్హత", hi: "उत्तीर्ण" },
    classes: "border-emerald-200 bg-emerald-50 text-emerald-800",
  },
  FAILED: {
    labels: { en: "Failed", te: "అనర్హత", hi: "असफल" },
    classes: "border-rose-200 bg-rose-50 text-rose-800",
  },
  MISSING_DATA: {
    labels: { en: "Missing Info", te: "సమాచారం లేదు", hi: "जानकारी अधूरी" },
    classes: "border-sky-200 bg-sky-50 text-sky-900",
  },
  UNVERIFIED_RULE: {
    labels: { en: "Unverified (Not Applied)", te: "ధృవీకరించబడలేదు", hi: "असत्यापित (लागू नहीं)" },
    classes: "border-amber-200 bg-amber-50 text-amber-900",
  },
  INVALID_DATA: {
    labels: { en: "Invalid Data", te: "చెల్లని డేటా", hi: "अमान्य डेटा" },
    classes: "border-rose-200 bg-rose-50 text-rose-800",
  },
  CONFLICTING_DATA: {
    labels: { en: "Conflicting Data", te: "విరుద్ధమైన డేటా", hi: "परस्पर विरोधी डेटा" },
    classes: "border-amber-200 bg-amber-50 text-amber-900",
  },
  MANUAL_REVIEW: {
    labels: { en: "Manual Review", te: "మాన్యువల్ సమీక్ష", hi: "मैन्युअल समीक्षा" },
    classes: "border-slate-300 bg-slate-100 text-slate-800",
  },
};

export function RuleEvalStatusBadge({
  status,
  lang = "en",
}: {
  status: RuleEvaluationStatus;
  lang?: Language;
}) {
  const cfg = RULE_EVAL_STYLES[status];
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${cfg.classes}`}
    >
      {cfg.labels[lang]}
    </span>
  );
}
