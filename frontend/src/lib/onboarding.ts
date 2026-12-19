import type { Language } from "../types/api";

export const ONBOARDING_STORAGE_KEY = "schemeproof_onboarding_v1";

export type OnboardingStep = {
  id: string;
  title: Record<Language, string>;
  description: Record<Language, string>;
  tip: Record<Language, string>;
  route: string;
};

export const ONBOARDING_STEPS: readonly OnboardingStep[] = [
  {
    id: "discover-schemes",
    route: "/schemes",
    title: {
      en: "1. Browse Verified Government Schemes",
      te: "1. ధృవీకరించిన ప్రభుత్వ పథకాలను చూడండి",
      hi: "1. सत्यापित सरकारी योजनाएं खोजें",
    },
    description: {
      en: "Search Central and Andhra Pradesh schemes by category, state, or verification status. Every listed rule cites its official .gov.in portal or Government Order.",
      te: "కేంద్ర మరియు ఆంధ్రప్రదేశ్ పథకాలను వర్గం లేదా ధృవీకరణ స్థితి ఆధారంగా శోధించండి. ప్రతి నియమం అధికారిక .gov.in మూలాన్ని చూపుతుంది.",
      hi: "केंद्र और आंध्र प्रदेश की योजनाओं को श्रेणी या सत्यापन स्थिति के अनुसार खोजें। हर नियम अपने आधिकारिक .gov.in पोर्टल से जुड़ा है।",
    },
    tip: {
      en: "Look for VERIFIED vs PARTIALLY_VERIFIED badges before applying.",
      te: "దరఖాస్తు చేసే ముందు VERIFIED లేదా PARTIALLY_VERIFIED బ్యాడ్జ్ చూడండి.",
      hi: "आवेदन से पहले VERIFIED या PARTIALLY_VERIFIED बैज अवश्य देखें।",
    },
  },
  {
    id: "check-eligibility",
    route: "/schemes/pm-kisan",
    title: {
      en: "2. Step-by-Step Deterministic Eligibility",
      te: "2. దశల వారీగా అర్హత తనిఖీ",
      hi: "2. क्रमबद्ध पात्रता जांच",
    },
    description: {
      en: "Answer simple one-question-at-a-time prompts to check if you qualify. Unknown answers can always be skipped without guessing, and sensitive IDs are never requested.",
      te: "ఒక్కో ప్రశ్నకు సమాధానం ఇచ్చి మీ అర్హతను తెలుసుకోండి. తెలియని ప్రశ్నలను దాటవేయవచ్చు; ఆధార్ లేదా బ్యాంక్ నంబర్లు అవసరం లేదు.",
      hi: "एक-एक करके सरल प्रश्नों के उत्तर दें। अनजान जानकारी छोड़ी जा सकती है और आधार/बैंक नंबर कभी नहीं मांगे जाते।",
    },
    tip: {
      en: "Rules marked NEEDS_REVIEW never produce a fake ELIGIBLE approval.",
      te: "NEEDS_REVIEW నియమాలు ఉన్నప్పుడు తప్పుడు ఆమోదం ఎప్పుడూ చూపబడదు.",
      hi: "NEEDS_REVIEW नियमों के साथ कभी भी झूठा ELIGIBLE निर्णय नहीं दिखाया जाता।",
    },
  },
  {
    id: "verify-messages",
    route: "/verify",
    title: {
      en: "3. Detect Fake & Misleading Forwards",
      te: "3. నకిలీ వాట్సాప్ / టెలిగ్రామ్ సందేశాలను గుర్తించండి",
      hi: "3. नकली व भ्रामक फ़ॉरवर्ड संदेश पहचानें",
    },
    description: {
      en: "Paste any WhatsApp, Telegram, or SMS message claiming free payouts, urgent deadlines, APK downloads, or UPI fees to verify links and claims offline.",
      te: "ఉచిత డబ్బు, APK డౌన్‌లోడ్ లేదా UPI ఫీజు అడిగే సందేశాన్ని అతికించి అది నిజమో నకిలీయో సెకన్లలో తనిఖీ చేయండి.",
      hi: "मुफ़्त पैसे, APK डाउनलोड या UPI शुल्क मांगने वाले संदेश पेस्ट करके ऑफ़लाइन जांचें कि वे असली हैं या नकली।",
    },
    tip: {
      en: "Never pay fees or share OTPs through forwarded links.",
      te: "ఫార్వర్డ్ లింకుల ద్వారా ఎప్పుడూ ఫీజు చెల్లించవద్దు లేదా ఓటీపీ చెప్పవద్దు.",
      hi: "फ़ॉरवर्ड लिंक के माध्यम से कभी शुल्क न दें या OTP साझा न करें।",
    },
  },
  {
    id: "grounded-assistant",
    route: "/assistant",
    title: {
      en: "4. Grounded Citizen AI Assistant",
      te: "4. సురక్షిత AI సహాయకుడు",
      hi: "4. सत्यापित AI सहायक",
    },
    description: {
      en: "Ask about scheme benefits, rules, or required documents in plain language. Answers rely strictly on database records and refuse to invent unlisted schemes.",
      te: "పథకాల ప్రయోజనాలు మరియు అవసరమైన పత్రాల గురించి సరళంగా అడగండి. సమాధానాలు ధృవీకరించిన డేటాబేస్ నుండి మాత్రమే వస్తాయి.",
      hi: "योजनाओं के लाभ और दस्तावेज़ों के बारे में सरल भाषा में पूछें। उत्तर केवल सत्यापित डेटाबेस रिकॉर्ड पर आधारित होते हैं।",
    },
    tip: {
      en: "Personal eligibility questions automatically guide you to the Python Eligibility Checker.",
      te: "వ్యక్తిగత అర్హత ప్రశ్నలు నేరుగా నిర్ధారిత అర్హత తనిఖీ సాధనానికి తీసుకెళ్తాయి.",
      hi: "व्यक्तिगत पात्रता प्रश्न स्वतः नियम-आधारित पात्रता जांच पृष्ठ पर ले जाते हैं।",
    },
  },
  {
    id: "language-voice",
    route: "/schemes",
    title: {
      en: "5. English, Telugu, Hindi & Voice Audio",
      te: "5. ఇంగ్లీష్, తెలుగు, హిందీ మరియు వాయిస్ సదుపాయం",
      hi: "5. अंग्रेज़ी, तेलुगु, हिन्दी और वॉइस सहायता",
    },
    description: {
      en: "Switch between EN, తెలుగు, and हिन्दी anytime from the top bar, and press Listen on eligibility, verification, or assistant results to hear spoken summaries.",
      te: "పై బార్ నుండి ఎప్పుడైనా EN, తెలుగు లేదా हिन्दी ఎంచుకోండి మరియు ఫలితాలను తెలుగు/హిందీ/ఇంగ్లీష్‌లో వినడానికి 'వినండి' నొక్కండి.",
      hi: "शीर्ष बार से कभी भी EN, తెలుగు या हिन्दी चुनें और परिणामों को सुनने के लिए 'सुनें' बटन दबाएं।",
    },
    tip: {
      en: "If your device lacks a language voice pack, readable text always stays visible.",
      te: "పరికరంలో వాయిస్ లేకపోతే, స్పష్టమైన తెలుగు వచనం ఎల్లప్పుడూ కనిపిస్తుంది.",
      hi: "यदि डिवाइस में वॉइस पैक नहीं है, तो पढ़ने योग्य पाठ हमेशा दिखाई देता है।",
    },
  },
];

export function nextOnboardingStep(current: number, total = ONBOARDING_STEPS.length): number {
  return Math.min(Math.max(0, total - 1), current + 1);
}

export function prevOnboardingStep(current: number): number {
  return Math.max(0, current - 1);
}

export function readOnboardingCompleted(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return window.localStorage.getItem(ONBOARDING_STORAGE_KEY) === "completed";
  } catch {
    return false;
  }
}

export function writeOnboardingCompleted(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(ONBOARDING_STORAGE_KEY, "completed");
  } catch {
    // Ignore storage restriction errors.
  }
}

export function resetOnboardingCompleted(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(ONBOARDING_STORAGE_KEY);
  } catch {
    // Ignore storage restriction errors.
  }
}
