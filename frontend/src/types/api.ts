export type Language = "en" | "te";

export type GovernmentLevel = "CENTRAL" | "STATE";

export type VerificationStatus =
  | "VERIFIED"
  | "PARTIALLY_VERIFIED"
  | "UNVERIFIED"
  | "OUTDATED";

export type ReviewStatus = "VERIFIED" | "NEEDS_REVIEW" | "OUTDATED";

export type EligibilityOutcome =
  | "ELIGIBLE"
  | "POTENTIALLY_ELIGIBLE"
  | "NOT_ELIGIBLE"
  | "INSUFFICIENT_INFORMATION"
  | "MANUAL_REVIEW";

export type RuleEvaluationStatus =
  | "PASSED"
  | "FAILED"
  | "MISSING_DATA"
  | "UNVERIFIED_RULE"
  | "INVALID_DATA"
  | "CONFLICTING_DATA"
  | "MANUAL_REVIEW";

export type LocalizedText = {
  en: string;
  te: string | null;
};

export type CategorySummary = {
  slug: string;
  name: LocalizedText;
};

export type Category = {
  slug: string;
  name: LocalizedText;
  description: LocalizedText | null;
  scheme_count: number;
};

export type CategoryList = {
  items: Category[];
  total: number;
};

export type SourceReference = {
  source_key: string;
  title: string;
  url: string;
  authority: string;
  document_type: string;
  published_date: string | null;
  accessed_at: string;
  notes: string | null;
};

export type EligibilityRule = {
  rule_key: string;
  field_name: string;
  operator: string;
  rule_value: Record<string, unknown>;
  description: LocalizedText;
  is_mandatory: boolean;
  is_exclusion: boolean;
  review_status: ReviewStatus;
  source_excerpt: string | null;
  source_key: string;
};

export type RequiredDocument = {
  document_key: string;
  name: LocalizedText;
  description: LocalizedText | null;
  is_mandatory: boolean;
  review_status: ReviewStatus;
  source_key: string;
};

export type SchemeSummary = {
  slug: string;
  name: LocalizedText;
  short_description: LocalizedText;
  category: CategorySummary;
  government_level: GovernmentLevel;
  state_code: string | null;
  official_url: string | null;
  verification_status: VerificationStatus;
  last_verified_at: string | null;
  is_active: boolean;
  sources_count: number;
  verified_rules_count: number;
  unverified_rules_count: number;
};

export type SchemeList = {
  items: SchemeSummary[];
  total: number;
  limit: number;
  offset: number;
};

export type SchemeDetail = {
  slug: string;
  name: LocalizedText;
  short_description: LocalizedText;
  benefit_summary: LocalizedText | null;
  department: LocalizedText;
  category: CategorySummary;
  government_level: GovernmentLevel;
  state_code: string | null;
  official_url: string | null;
  verification_status: VerificationStatus;
  last_verified_at: string | null;
  is_active: boolean;
  required_fields: string[];
  sources: SourceReference[];
  eligibility_rules: EligibilityRule[];
  required_documents: RequiredDocument[];
};

export type EligibilityCheckRequest = {
  fields: Record<string, unknown>;
  document_fields: Record<string, unknown>;
  exemptions: string[];
  verified_exemptions: string[];
  language: Language;
};

export type ConflictItem = {
  fields: string[];
  reason: string;
  values: Record<string, string>;
};

export type RuleEvaluationItem = {
  rule_key: string;
  field_name: string;
  operator: string;
  is_mandatory: boolean;
  is_exclusion: boolean;
  review_status: ReviewStatus;
  status: RuleEvaluationStatus;
  explanation: string;
  source_excerpt: string | null;
  source: SourceReference;
};

export type EligibilityAssessment = {
  scheme_slug: string;
  scheme_name: string;
  government_level: GovernmentLevel;
  state_code: string | null;
  scheme_verification_status: VerificationStatus;
  last_verified_at?: string | null;
  official_url?: string | null;
  benefit_summary?: LocalizedText | null;
  required_documents?: RequiredDocument[];
  outcome: EligibilityOutcome;
  is_definitive: boolean;
  summary: string;
  disclaimer: string;
  required_fields: string[];
  missing_fields: string[];
  conflicts: ConflictItem[];
  rule_results: RuleEvaluationItem[];
  verified_rules_count: number;
  unverified_rules_count: number;
  sources: SourceReference[];
};

export type ApiErrorDetail = {
  loc?: (string | number)[];
  msg: string;
  type?: string;
};

export type ApiErrorBody = {
  code: string;
  message: string;
  details?: ApiErrorDetail[] | null;
};

export type ApiEnvelope<T> =
  | { success: true; data: T }
  | { success: false; error: ApiErrorBody };

export type ApiResult<T> =
  | { ok: true; data: T }
  | {
      ok: false;
      status: number;
      code: string;
      message: string;
      details?: ApiErrorDetail[] | null;
    };

export type AssistantMode =
  | "AI_GENERATED"
  | "GROUNDED_FALLBACK"
  | "ELIGIBILITY_REDIRECT";

export type ExplanationFocus = "overview" | "benefits" | "documents" | "rules";

export type AssistantStatus = {
  available: boolean;
  configured_provider: "fallback" | "ollama" | "openai_compatible" | "gemini";
  llm_enabled: boolean;
  fallback_only: boolean;
  supported_languages: Language[];
};

export type SchemeExplainRequest = {
  language: Language;
  focus: ExplanationFocus;
};

export type SchemeExplanation = {
  scheme_slug: string;
  scheme_name: string;
  verification_status: VerificationStatus;
  language: Language;
  mode: AssistantMode;
  simple_summary: string;
  key_benefits: string[];
  verified_requirements: string[];
  unverified_items: string[];
  required_documents: RequiredDocument[];
  sources: SourceReference[];
  eligibility_checker_path: string;
  disclaimer: string;
  fallback_notice: string | null;
};

export type AssistantAskRequest = {
  question: string;
  scheme_slug?: string | null;
  language: Language;
};

export type MatchedSchemeSummary = {
  slug: string;
  name: LocalizedText;
  verification_status: VerificationStatus;
};

export type AssistantAnswer = {
  answer: string;
  mode: AssistantMode;
  language: Language;
  matched_schemes: MatchedSchemeSummary[];
  redirect_to_eligibility_checker: boolean;
  eligibility_checker_paths: string[];
  verified_facts_used: string[];
  unverified_warnings: string[];
  sources: SourceReference[];
  disclaimer: string;
  fallback_notice: string | null;
};
