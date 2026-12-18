import type { EligibilityRule, LocalizedText } from "@/types/api";

export type FieldControlKind = "boolean" | "number" | "select" | "text" | "manual";

export type DerivedFieldSpec = {
  fieldName: string;
  ruleKey: string;
  kind: FieldControlKind;
  label: string;
  description: LocalizedText;
  isMandatory: boolean;
  isExclusion: boolean;
  options?: string[];
  allowNoneOption?: boolean;
  unitHint?: string;
  min?: number;
  max?: number;
  manualReason?: string;
};

export type DerivedEligibilityFormSpec = {
  fields: DerivedFieldSpec[];
  exemptions: string[];
  unverifiedCount: number;
};

const NON_NEGATIVE_SUFFIXES = ["_inr", "_acres", "_sqft", "_percentage", "_pct", "_years", "_accounts", "_in_family"];
const PERCENTAGE_SUFFIXES = ["_percentage", "_pct"];
const INCLUSION_EQ_KEYS = ["required", "value", "state_code", "quota", "expected"];
const EXCLUSION_EQ_KEYS = ["excluded_if", "value", "expected", "required"];
const COLLECTION_KEYS = ["allowed", "values", "professions", "items", "in"];

const ACRONYM_LABELS: Record<string, string> = {
  inr: "(INR)",
  ekyc: "e-KYC",
  psu: "PSU",
  nri: "NRI",
  ay: "Assessment Year",
  sqft: "(sq. ft.)",
  lpg: "LPG",
  kyc: "KYC",
  bpl: "BPL",
  secc: "SECC",
  huf: "HUF",
  lor: "LoR",
  ap: "AP",
  go: "G.O.",
  ssy: "SSY",
  pmjdy: "PMJDY",
  rtc: "RTC",
  omc: "OMC",
};

function formatFieldLabel(fieldName: string): string {
  return fieldName
    .split("_")
    .filter(Boolean)
    .map((part) => {
      const mapped = ACRONYM_LABELS[part];
      if (mapped) return mapped;
      return part.charAt(0).toUpperCase() + part.slice(1);
    })
    .join(" ");
}

function getTargetValue(ruleValue: Record<string, unknown>, keys: string[]): unknown {
  for (const key of keys) {
    if (key in ruleValue) {
      return ruleValue[key];
    }
  }
  return undefined;
}

function deriveControlKind(rule: EligibilityRule): Pick<
  DerivedFieldSpec,
  "kind" | "options" | "allowNoneOption" | "unitHint" | "min" | "max" | "manualReason"
> {
  const { operator, rule_value: rv, field_name: fieldName, is_exclusion: isExclusion } = rule;

  if (operator === "CUSTOM") {
    return {
      kind: "manual",
      manualReason: "Custom policy rule requires manual verification.",
    };
  }

  if (operator === "EQ" || operator === "NEQ") {
    const keys = isExclusion ? EXCLUSION_EQ_KEYS : INCLUSION_EQ_KEYS;
    const target = getTargetValue(rv, keys);
    if (typeof target === "boolean") {
      return { kind: "boolean" };
    }
    if (typeof target === "number") {
      const isPct = PERCENTAGE_SUFFIXES.some((s) => fieldName.endsWith(s));
      const isNonNeg = fieldName === "age" || NON_NEGATIVE_SUFFIXES.some((s) => fieldName.endsWith(s));
      return {
        kind: "number",
        min: isNonNeg ? 0 : undefined,
        max: isPct ? 100 : undefined,
        unitHint: fieldName.endsWith("_inr") ? "INR (₹)" : isPct ? "%" : undefined,
      };
    }
    if (typeof target === "string") {
      return { kind: "text" };
    }
    return {
      kind: "manual",
      manualReason: "Rule comparison target requires manual review.",
    };
  }

  if (operator === "LT" || operator === "LTE" || operator === "GT" || operator === "GTE" || operator === "BETWEEN") {
    const isPct = PERCENTAGE_SUFFIXES.some((s) => fieldName.endsWith(s));
    const isNonNeg = fieldName === "age" || NON_NEGATIVE_SUFFIXES.some((s) => fieldName.endsWith(s));
    return {
      kind: "number",
      min: isNonNeg ? 0 : undefined,
      max: isPct ? 100 : undefined,
      unitHint: fieldName.endsWith("_inr") ? "INR (₹)" : isPct ? "%" : undefined,
    };
  }

  if (operator === "IN" || operator === "NOT_IN") {
    const raw = getTargetValue(rv, COLLECTION_KEYS);
    if (Array.isArray(raw)) {
      const options = raw.filter((item): item is string => typeof item === "string" && item.trim().length > 0);
      if (options.length > 0) {
        return {
          kind: "select",
          options,
          allowNoneOption: isExclusion && operator === "IN",
        };
      }
    }
    return {
      kind: "manual",
      manualReason: "Rule option list is unavailable; enter manually or consult official guidelines.",
    };
  }

  if (operator === "EXISTS") {
    return { kind: "text" };
  }

  return {
    kind: "manual",
    manualReason: `Unsupported rule operator '${operator}' requires manual review.`,
  };
}

export function deriveEligibilityFormSpec(rules: EligibilityRule[]): DerivedEligibilityFormSpec {
  const seenFields = new Set<string>();
  const fields: DerivedFieldSpec[] = [];
  const exemptionSet = new Set<string>();
  let unverifiedCount = 0;

  for (const rule of rules) {
    if (rule.review_status !== "VERIFIED") {
      unverifiedCount += 1;
      continue;
    }

    for (const key of ["exempt_categories", "exempt_vehicles"] as const) {
      const list = rule.rule_value[key];
      if (Array.isArray(list)) {
        for (const item of list) {
          if (typeof item === "string" && item.trim()) {
            exemptionSet.add(item.trim());
          }
        }
      }
    }

    if (seenFields.has(rule.field_name)) {
      continue;
    }
    seenFields.add(rule.field_name);

    const derived = deriveControlKind(rule);
    fields.push({
      fieldName: rule.field_name,
      ruleKey: rule.rule_key,
      label: formatFieldLabel(rule.field_name),
      description: rule.description,
      isMandatory: rule.is_mandatory,
      isExclusion: rule.is_exclusion,
      ...derived,
    });
  }

  return {
    fields,
    exemptions: Array.from(exemptionSet),
    unverifiedCount,
  };
}
