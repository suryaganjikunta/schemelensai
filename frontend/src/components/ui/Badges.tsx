import {
  AlertTriangleIcon,
  CheckCircleIcon,
  ClockIcon,
  HelpCircleIcon,
  ShieldCheckIcon,
  XCircleIcon,
} from "@/components/ui/Icons";
import type {
  EligibilityOutcome,
  GovernmentLevel,
  ReviewStatus,
  RuleEvaluationStatus,
  VerificationStatus,
} from "@/types/api";

const VERIFICATION_STYLES: Record<VerificationStatus, { label: string; classes: string }> = {
  VERIFIED: {
    label: "Verified",
    classes: "border-emerald-200 bg-emerald-50 text-emerald-800",
  },
  PARTIALLY_VERIFIED: {
    label: "Partially Verified",
    classes: "border-amber-200 bg-amber-50 text-amber-900",
  },
  UNVERIFIED: {
    label: "Unverified",
    classes: "border-slate-300 bg-slate-100 text-slate-800",
  },
  OUTDATED: {
    label: "Outdated",
    classes: "border-rose-200 bg-rose-50 text-rose-800",
  },
};

export function VerificationBadge({ status }: { status: VerificationStatus }) {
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
      {cfg.label}
    </span>
  );
}

const REVIEW_STYLES: Record<ReviewStatus, { label: string; classes: string }> = {
  VERIFIED: {
    label: "Verified Rule",
    classes: "border-emerald-200 bg-emerald-50 text-emerald-800",
  },
  NEEDS_REVIEW: {
    label: "Needs Review",
    classes: "border-amber-200 bg-amber-50 text-amber-900",
  },
  OUTDATED: {
    label: "Outdated",
    classes: "border-rose-200 bg-rose-50 text-rose-800",
  },
};

export function ReviewStatusBadge({ status }: { status: ReviewStatus }) {
  const cfg = REVIEW_STYLES[status];
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium ${cfg.classes}`}
    >
      {cfg.label}
    </span>
  );
}

export function GovernmentLevelBadge({
  level,
  stateCode,
}: {
  level: GovernmentLevel;
  stateCode: string | null;
}) {
  const isCentral = level === "CENTRAL";
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${
        isCentral
          ? "border-slate-300 bg-slate-100 text-slate-800"
          : "border-blue-200 bg-blue-50 text-blue-900"
      }`}
    >
      {isCentral ? "Central Scheme" : `State Scheme${stateCode ? ` · ${stateCode}` : ""}`}
    </span>
  );
}

const OUTCOME_STYLES: Record<EligibilityOutcome, { label: string; classes: string }> = {
  ELIGIBLE: {
    label: "Eligible",
    classes: "border-emerald-300 bg-emerald-50 text-emerald-900",
  },
  POTENTIALLY_ELIGIBLE: {
    label: "Potentially Eligible",
    classes: "border-amber-300 bg-amber-50 text-amber-950",
  },
  NOT_ELIGIBLE: {
    label: "Not Eligible",
    classes: "border-rose-300 bg-rose-50 text-rose-900",
  },
  INSUFFICIENT_INFORMATION: {
    label: "Insufficient Information",
    classes: "border-sky-300 bg-sky-50 text-sky-900",
  },
  MANUAL_REVIEW: {
    label: "Manual Review Required",
    classes: "border-slate-300 bg-slate-100 text-slate-900",
  },
};

export function OutcomeBadge({ outcome }: { outcome: EligibilityOutcome }) {
  const cfg = OUTCOME_STYLES[outcome];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm font-semibold ${cfg.classes}`}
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
      {cfg.label}
    </span>
  );
}

const RULE_EVAL_STYLES: Record<RuleEvaluationStatus, { label: string; classes: string }> = {
  PASSED: { label: "Passed", classes: "border-emerald-200 bg-emerald-50 text-emerald-800" },
  FAILED: { label: "Failed", classes: "border-rose-200 bg-rose-50 text-rose-800" },
  MISSING_DATA: { label: "Missing Info", classes: "border-sky-200 bg-sky-50 text-sky-900" },
  UNVERIFIED_RULE: {
    label: "Unverified (Not Applied)",
    classes: "border-amber-200 bg-amber-50 text-amber-900",
  },
  INVALID_DATA: { label: "Invalid Data", classes: "border-rose-200 bg-rose-50 text-rose-800" },
  CONFLICTING_DATA: {
    label: "Conflicting Data",
    classes: "border-amber-200 bg-amber-50 text-amber-900",
  },
  MANUAL_REVIEW: {
    label: "Manual Review",
    classes: "border-slate-300 bg-slate-100 text-slate-800",
  },
};

export function RuleEvalStatusBadge({ status }: { status: RuleEvaluationStatus }) {
  const cfg = RULE_EVAL_STYLES[status];
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${cfg.classes}`}
    >
      {cfg.label}
    </span>
  );
}
