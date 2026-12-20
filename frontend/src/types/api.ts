export type Language = "en" | "te" | "hi";

export type ApiLanguage = "en" | "te";

export type VerifyApiLanguage = "en" | "te" | "hi";

export type ConfidenceLevel = "HIGH" | "MEDIUM" | "LOW";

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
  hi?: string | null;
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

export type AlternativeSchemeItem = {
  slug: string;
  name: LocalizedText;
  category_slug: string;
  government_level: GovernmentLevel;
  state_code: string | null;
  verification_status: VerificationStatus;
  outcome: EligibilityOutcome;
  benefit_summary: LocalizedText | null;
  official_url: string | null;
  reason: string;
  checker_path: string;
};

export type SchemeDetail = {
  slug: string;
  name: LocalizedText;
  short_description: LocalizedText;
  benefit_summary: LocalizedText | null;
  application_process?: LocalizedText | null;
  application_url?: string | null;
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
  application_url?: string | null;
  benefit_summary?: LocalizedText | null;
  application_process?: LocalizedText | null;
  required_documents?: RequiredDocument[];
  alternative_schemes?: AlternativeSchemeItem[];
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

export type UserRole = "CITIZEN" | "ADMIN";

export type UserProfile = {
  id: string;
  username: string;
  email: string;
  full_name: string | null;
  role: UserRole;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
};

export type AuthLoginPayload = {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: UserProfile;
};

export type SessionState = {
  authenticated: boolean;
  user: UserProfile | null;
};

export type AdminOverview = {
  total_users: number;
  active_users: number;
  admin_users: number;
  citizen_users: number;
  total_schemes: number;
  schemes_by_verification_status: Record<string, number>;
  total_audit_logs: number;
};

export type AdminUserList = {
  items: UserProfile[];
  total: number;
  limit: number;
  offset: number;
};

export type AdminAuditLogItem = {
  id: string;
  admin_user_id: string;
  admin_username: string | null;
  action: string;
  target_type: string | null;
  target_id: string | null;
  summary: string;
  created_at: string;
};

export type AdminAuditLogList = {
  items: AdminAuditLogItem[];
  total: number;
  limit: number;
  offset: number;
};

export type MessageChannel = "WHATSAPP" | "TELEGRAM" | "OCR_TEXT" | "WEB_PASTE" | "OTHER";

export type VerificationVerdict =
  | "LIKELY_GENUINE"
  | "MISLEADING"
  | "LIKELY_FAKE"
  | "UNKNOWN_NEEDS_REVIEW";

export type IndicatorSeverity = "POSITIVE" | "WARNING" | "CRITICAL";

export type UrlTrustStatus =
  | "OFFICIAL_MATCHED"
  | "OFFICIAL_GOV_DOMAIN"
  | "URL_SHORTENER"
  | "SUSPICIOUS_DOMAIN"
  | "UNVERIFIED_EXTERNAL";

export type ClaimCheckStatus = "SUPPORTED" | "CONTRADICTED" | "UNVERIFIED";

export type VerificationIndicatorItem = {
  code: string;
  severity: IndicatorSeverity;
  title: string;
  detail: string;
};

export type SuspiciousPhraseItem = {
  code: string;
  category: string;
  severity: IndicatorSeverity;
  matched_phrase: string;
  snippet: string;
  reason: string;
};

export type UrlCheckItem = {
  url: string;
  host: string;
  status: UrlTrustStatus;
  matched_scheme_slug: string | null;
  official_url: string | null;
  reason: string;
  is_suspicious: boolean;
};

export type ClaimCheckItem = {
  claim_type: string;
  claimed_text: string;
  status: ClaimCheckStatus;
  expected_summary: string | null;
  source_key: string | null;
  reason: string;
};

export type MatchedVerifiedSchemeItem = {
  slug: string;
  name: LocalizedText;
  verification_status: VerificationStatus;
  official_url: string | null;
};

export type ClassifierAssessmentItem = {
  predicted_label: string;
  confidence: number;
  probabilities: Record<string, number>;
  top_risk_terms: string[];
  train_sample_count: number;
  model_name?: string;
  calibration_note?: string;
};

export type EvidenceBreakdownItem = {
  detected_evidence: string[];
  inferred_risk: string[];
  missing_evidence: string[];
  uncertainty_notes: string[];
  score_interpretation: string;
};

export type RiskBreakdownItem = {
  url_risk: number;
  phrase_risk: number;
  claim_risk: number;
  classifier_risk: number;
  total_risk: number;
  note: string;
};

export type HighlightSpanItem = {
  start: number;
  end: number;
  text: string;
  code: string;
  category: string;
  severity: IndicatorSeverity;
  reason: string;
};

export type MessageVerifyRequest = {
  message: string;
  channel: MessageChannel;
  language: VerifyApiLanguage;
  scheme_slug?: string | null;
};

export type MessageVerifyResult = {
  verdict: VerificationVerdict;
  basis_note: string;
  summary: string;
  channel: MessageChannel;
  language: VerifyApiLanguage;
  matched_schemes: MatchedVerifiedSchemeItem[];
  indicators: VerificationIndicatorItem[];
  suspicious_phrases: SuspiciousPhraseItem[];
  urls: UrlCheckItem[];
  suspicious_urls: UrlCheckItem[];
  claim_checks: ClaimCheckItem[];
  official_sources: SourceReference[];
  recommended_actions: string[];
  disclaimer: string;
  highlighted_terms: string[];
  classifier_assessment: ClassifierAssessmentItem | null;
  risk_score?: number;
  confidence_level?: ConfidenceLevel;
  confidence_reason?: string;
  risk_breakdown?: RiskBreakdownItem | null;
  analyzed_text?: string;
  span_reference?: "redacted_normalized_text";
  highlight_spans?: HighlightSpanItem[];
  evidence_breakdown?: EvidenceBreakdownItem | null;
};

export type OcrCapabilityStatus = {
  available: boolean;
  engine: string;
  supported_formats: string[];
  supported_languages: string[];
  max_upload_bytes: number;
  setup_hint: string | null;
};

export type OcrExtractionMetadata = {
  engine: string;
  image_media_type: string;
  image_width: number;
  image_height: number;
  image_size_bytes: number;
  raw_ocr_text: string;
  normalized_ocr_text: string;
  removed_chrome_lines: string[];
  repairs_applied: string[];
  warnings: string[];
  ocr_duration_ms?: number;
};

export type ScreenshotVerifyResult = {
  ocr: OcrExtractionMetadata;
  verification: MessageVerifyResult;
};

export type R2ClassMetrics = {
  label: string;
  support: number;
  tp: number;
  fp: number;
  fn: number;
  precision: number;
  recall: number;
  f1: number;
};

export type R2ModelMetrics = {
  model_name: string;
  total_evaluated: number;
  correct: number;
  accuracy: number;
  macro_precision: number;
  macro_recall: number;
  macro_f1: number;
  fake_precision: number;
  fake_recall: number;
  fake_f1: number;
  avg_latency_ms: number;
  false_positives_genuine_flagged?: number;
  false_negatives_fake_missed_as_genuine?: number;
  false_negatives_fake_missed_total?: number;
  mean_confidence_correct?: number | null;
  mean_confidence_incorrect?: number | null;
  bootstrap_ci_95?: {
    n_bootstrap: number;
    confidence: number;
    accuracy_ci: [number, number];
    macro_f1_ci: [number, number];
  };
  per_class: Record<string, R2ClassMetrics>;
  confusion_matrix: Record<string, Record<string, number>>;
  predicted_columns: string[];
  misclassified_samples: Array<{
    id: string;
    true_label: string;
    predicted_label: string;
    provenance: string;
    language: string;
    text_preview: string;
  }>;
};

export type R2CrossValidationModel = {
  model_name: string;
  k_folds: number;
  fold_accuracies: number[];
  fold_macro_f1s: number[];
  mean_accuracy: number;
  std_accuracy: number;
  mean_macro_f1: number;
  std_macro_f1: number;
};

export type R2EvaluationMetrics = {
  evaluated_at: string;
  dataset_version: string;
  seed: number;
  test_ratio: number;
  total_records: number;
  train_count: number;
  test_count: number;
  schemes_covered_count: number;
  label_distribution: Record<string, number>;
  train_label_distribution: Record<string, number>;
  test_label_distribution: Record<string, number>;
  provenance_distribution: Record<string, number>;
  language_distribution: Record<string, number>;
  language_label_distribution: Record<string, Record<string, number>>;
  leakage_checks: {
    exact_id_overlap: number;
    exact_text_overlap: number;
    near_duplicate_count_0_92: number;
    cross_split_near_duplicate_count_0_80: number;
    cross_split_template_overlap_count: number;
  };
  honesty_disclosure: string;
  models: Record<string, R2ModelMetrics>;
  cross_validation: {
    k_folds: number;
    seed: number;
    lexical_only: R2CrossValidationModel;
    hybrid_feature: R2CrossValidationModel;
    improved_linear?: R2CrossValidationModel;
  };
  calibration_comparison?: {
    note: string;
    baseline_hybrid_nb: {
      brier_score: number;
      ece: number;
      temperature: number;
    };
    improved_linear: {
      brier_score: number;
      ece: number;
      temperature: number;
    };
  };
  per_language_metrics?: Record<
    string,
    {
      support: number;
      correct: number;
      accuracy: number;
      macro_f1: number;
      low_support_warning: boolean;
    }
  >;
  baseline_vs_improved?: {
    reference_label: string;
    baseline_hybrid_verifier_f1: number;
    baseline_hybrid_verifier_acc: number;
    baseline_hybrid_verifier_fake_precision: number;
    baseline_hybrid_verifier_fake_recall: number;
    improved_hybrid_verifier_f1: number;
    improved_hybrid_verifier_acc: number;
    improved_hybrid_verifier_fake_precision: number;
    improved_hybrid_verifier_fake_recall: number;
    delta_f1: number;
    delta_acc: number;
    delta_fake_precision: number;
  };
  error_analysis_by_language: Record<
    string,
    { evaluated: number; correct: number; errors: number }
  >;
  production_runtime_metadata?: {
    active_pipeline: string;
    active_classifier_class: string;
    active_training_split: string;
    active_calibration_temperature: number;
    standalone_nb_deployed: boolean;
    escalation_rule: string;
    offline_vs_live_note: string;
  };
  v3_benchmark?: R2V3Benchmark | null;
};

export type R2V3SplitBlock = {
  total: number;
  models: Record<string, R2ModelMetrics>;
  calibration_comparison: {
    note: string;
    baseline_hybrid_nb: { brier_score: number; ece: number; temperature: number };
    improved_linear: { brier_score: number; ece: number; temperature: number };
  };
  per_language_metrics: Record<
    string,
    {
      support: number;
      correct: number;
      accuracy: number;
      macro_f1: number;
      low_support_warning: boolean;
    }
  >;
};

export type R2V3Benchmark = {
  dataset_version: string;
  independent_version: string;
  total_records: number;
  independent_records: number;
  split_methodology: string;
  split_sizes: {
    train: number;
    val: number;
    test: number;
    independent_test: number;
  };
  label_distribution: Record<string, number>;
  independent_label_distribution: Record<string, number>;
  provenance_distribution: Record<string, number>;
  independent_provenance_distribution: Record<string, number>;
  synthetic_percentage: number;
  independent_synthetic_percentage: number;
  language_distribution: Record<string, number>;
  language_label_distribution: Record<string, Record<string, number>>;
  category_distribution: Record<string, number>;
  unique_campaign_groups: number;
  independent_unique_campaign_groups: number;
  unscoped_missing_scheme_count: number;
  leakage_checks: {
    exact_id_overlap: number;
    exact_text_overlap: number;
    group_overlap_train_test: number;
    group_overlap_train_val: number;
    group_overlap_v3_independent: number;
    template_overlap_train_test: number;
    template_overlap_v3_independent: number;
    near_dup_0_80_train_test: number;
    near_dup_0_80_v3_independent: number;
    overlap_with_v2_held_out_test: number;
    internal_near_dups_v3_0_92: number;
    internal_near_dups_independent_0_92: number;
  };
  controlled_vs_real_world_note: string;
  dataset_audit_v2: {
    dataset_version: string;
    total_records: number;
    synthetic_percentage: number;
    unscoped_missing_scheme_count: number;
    source_ref_overlap_across_split: string;
    scheme_overlap_across_split: number;
    criteria_overlap_across_split: string;
    url_presence_pct_by_label: Record<string, number>;
    key_weaknesses: string[];
  };
  train_only_group_cv: {
    k_folds: number;
    seed: number;
    split_method: string;
    lexical_only: R2CrossValidationModel;
    hybrid_feature: R2CrossValidationModel;
    improved_linear: R2CrossValidationModel;
  };
  validation_set: R2V3SplitBlock;
  group_held_out_test: R2V3SplitBlock;
  independent_test: R2V3SplitBlock;
  robustness_audit: {
    total_cases: number;
    passed_cases: number;
    pass_rate: number;
    false_positives_genuine: number;
    false_negatives_fake: number;
    invariance_pairs_total: number;
    invariance_pairs_consistent: number;
    invariance_consistency_rate: number;
    by_slice: Record<string, { total: number; passed: number }>;
    failures: Array<{ slice: string; expected: string; predicted: string; preview: string }>;
  };
  limitations: string[];
};

export type FreshnessStatus = "FRESH" | "AGING" | "STALE" | "UNKNOWN";

export type SourceRegistryItem = {
  source_key: string;
  title: string;
  url: string;
  authority: string;
  document_type: string;
  published_date: string | null;
  accessed_at: string;
  age_days: number;
  freshness_status: FreshnessStatus;
  notes: string | null;
};

export type SourceRegistryScheme = {
  slug: string;
  name: LocalizedText;
  government_level: GovernmentLevel;
  state_code: string | null;
  verification_status: VerificationStatus;
  official_url: string | null;
  last_verified_at: string | null;
  verified_rules_count: number;
  needs_review_rules_count: number;
  change_fingerprint: string;
  sources: SourceRegistryItem[];
};

export type SourceRegistryResponse = {
  summary: {
    total_schemes: number;
    total_sources: number;
    central_schemes: number;
    state_schemes: number;
    by_verification_status: Record<string, number>;
    freshness_counts: Record<string, number>;
  };
  schemes: SourceRegistryScheme[];
};

export type SchemeRecommendationItem = {
  slug: string;
  name: LocalizedText;
  category_slug: string;
  government_level: GovernmentLevel;
  state_code: string | null;
  verification_status: VerificationStatus;
  outcome: EligibilityOutcome;
  is_definitive: boolean;
  relevance_score: number;
  summary: string;
  reasons: string[];
  benefit_summary: LocalizedText | null;
  application_process?: LocalizedText | null;
  application_url?: string | null;
  missing_fields: string[];
  passed_rules_count?: number;
  failed_rules_count?: number;
  missing_rules_count?: number;
  required_documents_count: number;
  verified_rules_count: number;
  unverified_rules_count: number;
  last_verified_at: string | null;
  source_freshness: FreshnessStatus;
  official_url: string | null;
  checker_path: string;
};

export type SchemeRecommendResponse = {
  total_evaluated: number;
  recommended_count: number;
  excluded_count: number;
  profile_fields_mapped: string[];
  profile_conflicts?: string[];
  excluded_schemes?: Array<{ slug: string; name: LocalizedText; reason: string }>;
  recommendations: SchemeRecommendationItem[];
  disclaimer: string;
};

export type CitizenBookmarkItem = {
  id: string;
  scheme_slug: string;
  created_at: string;
};

export type CitizenBookmarkList = {
  items: CitizenBookmarkItem[];
  total: number;
};

export type CitizenEligibilityRecord = {
  id: string;
  scheme_slug: string;
  outcome: EligibilityOutcome;
  is_definitive: boolean;
  summary: string;
  verified_rules_count: number;
  unverified_rules_count: number;
  missing_fields: string[];
  created_at: string;
};

export type CitizenEligibilityRecordList = {
  items: CitizenEligibilityRecord[];
  total: number;
};

export type SecurityAuditLogItem = {
  id: string;
  timestamp: string;
  actor_id: string | null;
  actor_username?: string | null;
  actor_role: string;
  action: string;
  target_resource: string;
  success: boolean;
  metadata_json: Record<string, unknown>;
};

export type SecurityAuditLogList = {
  items: SecurityAuditLogItem[];
  total: number;
  limit: number;
  offset: number;
};

export type DailyCountPoint = {
  date: string;
  count: number;
};

export type DistributionPoint = {
  label: string;
  count: number;
};

export type AdminDashboardStats = {
  generated_at: string;
  cards: {
    total_users: number;
    citizen_users: number;
    admin_users: number;
    active_users: number;
    total_schemes: number;
    active_schemes: number;
    total_verifications: number;
    suspicious_verifications: number;
    total_eligibility_checks: number;
    total_admin_activities: number;
    pending_fraud_reports: number;
    failed_logins_count: number;
  };
  charts: {
    verification_daily_trend: DailyCountPoint[];
    verification_verdict_distribution: DistributionPoint[];
    eligibility_daily_trend: DailyCountPoint[];
    user_registration_daily_trend: DailyCountPoint[];
  };
  recent_activities: Array<{
    id: string;
    action: string;
    actor: string;
    target: string;
    summary: string;
    created_at: string | null;
  }>;
  latest_scheme_updates: Array<{
    slug: string;
    name: LocalizedText;
    verification_status: VerificationStatus;
    is_active: boolean;
    last_verified_at: string | null;
    updated_at: string | null;
  }>;
  system_status: {
    api_status: string;
    database_up: boolean;
    ocr_ready: boolean;
    ocr_engine: string;
    telegram_mode: string;
    telegram_polling_active: boolean;
    ai_provider: string;
    app_env: string;
  };
};

export type AdminSchemeListItem = {
  slug: string;
  name: LocalizedText;
  short_description: LocalizedText;
  department: LocalizedText;
  benefit_summary: LocalizedText | null;
  application_process: LocalizedText | null;
  application_url: string | null;
  official_url: string | null;
  category_slug: string;
  category_name: LocalizedText;
  government_level: GovernmentLevel;
  state_code: string | null;
  verification_status: VerificationStatus;
  is_active: boolean;
  last_verified_at: string | null;
  updated_at: string | null;
  sources_count: number;
  documents_count: number;
  verified_rules_count: number;
  unverified_rules_count: number;
};

export type AdminSchemeList = {
  items: AdminSchemeListItem[];
  total: number;
  limit: number;
  offset: number;
};

export type AdminUserActivity = {
  user: UserProfile;
  bookmarks_count: number;
  saved_eligibility_records_count: number;
  recent_events: Array<{
    id: string;
    timestamp: string | null;
    action: string;
    target_resource: string;
    success: boolean;
    metadata_json: Record<string, unknown>;
  }>;
};

export type AdminVerificationEventItem = {
  id: string;
  created_at: string | null;
  channel: string;
  language: string;
  verdict: VerificationVerdict;
  risk_score: number;
  confidence_level: ConfidenceLevel;
  matched_scheme_slug: string | null;
  redacted_excerpt: string;
  explanation_summary: string;
  risk_categories: string[];
};

export type AdminVerificationMonitoring = {
  summary: {
    total_requests: number;
    likely_fake_count: number;
    misleading_count: number;
    likely_genuine_count: number;
    unknown_needs_review_count: number;
  };
  distribution: DistributionPoint[];
  daily_trend: DailyCountPoint[];
  top_risk_categories: Array<{ category: string; count: number }>;
  classifier_info: {
    active_model: string;
    v3_linear_deployed: boolean;
    unknown_abstention_enforced: boolean;
    ml_can_grant_genuine: boolean;
    runtime_metadata: Record<string, unknown> | null;
  };
  items: AdminVerificationEventItem[];
  total: number;
  limit: number;
  offset: number;
};

export type AdminEligibilityMonitoring = {
  summary: {
    total_checks: number;
    eligible_count: number;
    potentially_eligible_count: number;
    not_eligible_count: number;
    missing_info_cases: number;
    manual_review_count: number;
    scheme_verification_counts: Record<string, number>;
  };
  outcome_distribution: DistributionPoint[];
  most_checked_schemes: Array<{ scheme_slug: string; count: number }>;
  daily_trend: DailyCountPoint[];
  recent_checks: Array<{
    id: string;
    created_at: string | null;
    scheme_slug: string;
    outcome: EligibilityOutcome;
    is_definitive: boolean;
    missing_fields_count: number;
    conflicts_count: number;
    language: string;
  }>;
  schemes: Array<{
    slug: string;
    name: LocalizedText;
    government_level: GovernmentLevel;
    state_code: string | null;
    verification_status: VerificationStatus;
    is_active: boolean;
    last_verified_at: string | null;
    official_url: string | null;
    sources_count: number;
    verified_rules_count: number;
    unverified_rules_count: number;
    checks_count: number;
  }>;
  schemes_total: number;
  limit: number;
  offset: number;
};

export type AdminSecurityCenter = {
  generated_at: string;
  authentication: {
    password_kdf: string;
    session_transport: string;
    persistent_token_revocation: boolean;
    token_ttl_minutes: number;
    auth_secret_configured: boolean;
  };
  rbac: {
    backend_enforced: boolean;
    roles: string[];
    citizen_idor_protection: boolean;
    audit_logs_read_only: boolean;
  };
  infrastructure: {
    api_status: string;
    database_up: boolean;
    database_dialect: string;
    postgresql_live_tested: boolean;
    security_headers: string[];
  };
  rate_limits: {
    store: string;
    window_seconds: number;
    auth_login_limit: number;
    protected_api_limit: number;
    verify_and_eligibility_limit: number;
    max_request_body_bytes: number;
  };
  environment: {
    app_env: string;
    database_url_set: boolean;
    cors_origins_count: number;
    wildcard_cors: boolean;
    ai_provider: string;
    telegram_mode: string;
    telegram_token_set: boolean;
  };
  event_counts: {
    failed_logins: number;
    successful_logins: number;
    rbac_forbidden: number;
    idor_denied: number;
    rate_limit_exceeded: number;
  };
  evaluation_artifacts: {
    r2_hybrid_verifier: {
      dataset_version: string | null;
      evaluated_at: string | null;
      accuracy: number | null;
      macro_f1: number | null;
    } | null;
    r3_rule_engine: {
      evaluated_at: string | null;
      total_profiles: number | null;
      passed_profiles: number | null;
      failed_profiles: number | null;
      rule_engine_accuracy: number | null;
      meets_target: boolean | null;
    } | null;
  };
  recent_security_events: SecurityAuditLogItem[];
};

export type FraudModerationStatus =
  | "PENDING_REVIEW"
  | "CONFIRMED_SCAM"
  | "NEEDS_INFO"
  | "DISMISSED";

export type FraudReportItem = {
  id: string;
  redacted_excerpt: string;
  channel: string;
  language: string;
  auto_verdict: string;
  risk_score: number;
  extracted_domains: string[];
  detected_patterns: string[];
  matched_scheme_slug: string | null;
  moderation_status: FraudModerationStatus;
  moderator_note: string | null;
  reviewed_at: string | null;
  created_at: string | null;
};

export type FraudAlertTrends = {
  total_reports: number;
  confirmed_scam_count: number;
  pending_review_count: number;
  needs_info_count: number;
  dismissed_count: number;
  top_suspicious_domains: Array<{ domain: string; count: number }>;
  top_scam_patterns: Array<{ pattern: string; count: number }>;
  top_targeted_schemes: Array<{ scheme_slug: string; count: number }>;
  confirmed_alerts: FraudReportItem[];
  honesty_note: string;
};

export type AdminFraudReportList = {
  items: FraudReportItem[];
  total: number;
  limit: number;
  offset: number;
};

export type AdminMonitoringSnapshot = {
  generated_at: string;
  system: {
    database_up: boolean;
    ocr_ready: boolean;
    ocr_engine: string;
    ocr_startup_ms: number | null;
    telegram_mode: string;
    telegram_polling_active: boolean;
    ai_provider: string;
  };
  source_registry_summary: SourceRegistryResponse["summary"];
  fraud_reports_summary: {
    total_reports: number;
    confirmed_scam_count: number;
    pending_review_count: number;
    needs_info_count: number;
    dismissed_count: number;
  };
  r2_evaluation_summary: {
    evaluated_at: string | null;
    dataset_version: string | null;
    total_records: number | null;
    test_count: number | null;
    accuracy: number | null;
    macro_f1: number | null;
    fake_precision: number | null;
    fake_recall: number | null;
  } | null;
};
