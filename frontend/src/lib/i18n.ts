import type { Language, LocalizedText } from "@/types/api";

export function parseLanguage(raw: string | string[] | undefined): Language {
  const value = Array.isArray(raw) ? raw[0] : raw;
  return value === "te" ? "te" : "en";
}

export function pickLocalized(
  text: LocalizedText | null | undefined,
  lang: Language,
): { text: string; isFallback: boolean } {
  if (!text) return { text: "", isFallback: false };
  if (lang === "te") {
    const te = text.te?.trim();
    if (te) return { text: te, isFallback: false };
    return { text: text.en, isFallback: true };
  }
  return { text: text.en, isFallback: false };
}

export function withLang(href: string, lang: Language): string {
  if (lang === "en") return href;
  const separator = href.includes("?") ? "&" : "?";
  return `${href}${separator}lang=te`;
}

export const UI_COPY: Record<
  Language,
  {
    navHome: string;
    navSchemes: string;
    tagline: string;
    heroTitle: string;
    heroSubtitle: string;
    exploreSchemes: string;
    howItWorksBtn: string;
    systemStatus: string;
    categoriesTitle: string;
    featuredSchemesTitle: string;
    viewAllSchemes: string;
    discoverTitle: string;
    discoverSubtitle: string;
    checkEligibility: string;
    fallbackNotice: string;
  }
> = {
  en: {
    navHome: "Home",
    navSchemes: "Discover Schemes",
    tagline: "Discover. Verify. Qualify. Empower.",
    heroTitle: "Government benefits, verified against official sources.",
    heroSubtitle:
      "Explore Central and State welfare schemes with transparent source citations, explicit verification statuses, and deterministic rule-by-rule eligibility checks.",
    exploreSchemes: "Browse Verified Schemes",
    howItWorksBtn: "How Verification Works",
    systemStatus: "System status",
    categoriesTitle: "Scheme Categories",
    featuredSchemesTitle: "Registered Government Schemes",
    viewAllSchemes: "View all schemes",
    discoverTitle: "Discover Government Schemes",
    discoverSubtitle:
      "Search and filter Central and State schemes. Every eligibility rule is linked to an official government source and flagged when pending review.",
    checkEligibility: "View details & check eligibility",
    fallbackNotice:
      "Some official text is shown in English where a verified Telugu government translation is not yet available.",
  },
  te: {
    navHome: "హోమ్",
    navSchemes: "పథకాలు చూడండి",
    tagline: "Discover. Verify. Qualify. Empower.",
    heroTitle: "అధికారిక ప్రభుత్వ ఆధారాలతో పథకాల అర్హత నిర్ధారణ.",
    heroSubtitle:
      "కేంద్ర మరియు రాష్ట్ర సంక్షేమ పథకాలను అధికారిక మూలాలు, ధృవీకరణ స్థితి మరియు నిబంధనల వారీగా స్పష్టమైన అర్హత తనిఖీలతో పరిశీలించండి.",
    exploreSchemes: "పథకాలను చూడండి",
    howItWorksBtn: "ధృవీకరణ విధానం",
    systemStatus: "సిస్టమ్ స్థితి",
    categoriesTitle: "పథకాల వర్గాలు",
    featuredSchemesTitle: "నమోదైన ప్రభుత్వ పథకాలు",
    viewAllSchemes: "అన్ని పథకాలు",
    discoverTitle: "ప్రభుత్వ పథకాలను అన్వేషించండి",
    discoverSubtitle:
      "కేంద్ర మరియు రాష్ట్ర పథకాలను శోధించండి. ప్రతి అర్హత నిబంధన అధికారిక ప్రభుత్వ మూలంతో అనుసంధానించబడి ఉంటుంది.",
    checkEligibility: "వివరాలు & అర్హత తనిఖీ",
    fallbackNotice:
      "అధికారిక తెలుగు అనువాదం ఇంకా అందుబాటులో లేని చట్టపరమైన నిబంధనలు ఇంగ్లీష్‌లో చూపబడుతున్నాయి.",
  },
};
