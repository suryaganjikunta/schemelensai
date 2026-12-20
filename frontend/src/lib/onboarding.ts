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
    id: "select-language",
    route: "/",
    title: {
      en: "1. Select Your Preferred Language",
      te: "1. మీకు నచ్చిన భాషను ఎంచుకోండి",
      hi: "1. अपनी पसंदीदा भाषा चुनें",
    },
    description: {
      en: "Switch between English (EN), Telugu (తెలుగు), and Hindi (हिन्दी) anytime from the top bar or right inside this guide. Your choice stays saved across pages and reloads.",
      te: "పై బార్ నుండి లేదా ఈ మార్గదర్శి నుండే ఎప్పుడైనా ఇంగ్లీష్ (EN), తెలుగు లేదా హిందీ (हिन्दी) ఎంచుకోండి. మీరు ఎంచుకున్న భాష అన్ని పేజీలలో సేవ్ అవుతుంది.",
      hi: "शीर्ष बार से या इसी मार्गदर्शिका से कभी भी अंग्रेज़ी (EN), तेलुगु (తెలుగు) या हिन्दी (हिन्दी) चुनें। आपकी पसंद सभी पृष्ठों पर सहेजी रहती है।",
    },
    tip: {
      en: "If a scheme record has no Hindi translation yet, SchemeProof AI shows a clear English/Telugu fallback banner.",
      te: "తెలుగు లేదా హిందీ అనువాదం ఇంకా లేని అధికారిక ఆధారాలను స్పష్టమైన ఫాల్‌బ్యాక్ గమనికతో చూపిస్తాము.",
      hi: "यदि किसी योजना रिकॉर्ड का हिन्दी अनुवाद उपलब्ध नहीं है, तो स्पष्ट फ़ॉलबैक सूचना के साथ अंग्रेज़ी/तेलुगु मूल दिखाया जाता है।",
    },
  },
  {
    id: "verify-messages",
    route: "/verify",
    title: {
      en: "2. Verify Suspicious Messages & Screenshots",
      te: "2. అనుమానాస్పద సందేశాలు & స్క్రీన్‌షాట్‌లను తనిఖీ చేయండి",
      hi: "2. संदिग्ध संदेश और स्क्रीनशॉट जांचें",
    },
    description: {
      en: "Paste any WhatsApp, Telegram, or SMS forward—or upload a screenshot—claiming free money, urgent deadlines, APK downloads, or UPI fees to check links and claims offline.",
      te: "ఉచిత డబ్బు, తక్షణ గడువు, APK డౌన్‌లోడ్ లేదా UPI ఫీజు అడిగే సందేశాన్ని అతికించండి లేదా స్క్రీన్‌షాట్ అప్‌లోడ్ చేసి నిజమో నకిలీయో సెకన్లలో తెలుసుకోండి.",
      hi: "मुफ़्त पैसे, तुरंत अंतिम तिथि, APK डाउनलोड या UPI शुल्क मांगने वाले संदेश पेस्ट करें या स्क्रीनशॉट अपलोड कर ऑफ़लाइन जांचें कि वे असली हैं या नकली।",
    },
    tip: {
      en: "Never pay registration fees or share OTPs through forwarded chat links.",
      te: "ఫార్వర్డ్ లింకుల ద్వారా ఎప్పుడూ ఫీజు చెల్లించవద్దు లేదా ఓటీపీ పంచుకోవద్దు.",
      hi: "फ़ॉरवर्ड लिंक के माध्यम से कभी शुल्क न दें या OTP साझा न करें।",
    },
  },
  {
    id: "check-eligibility",
    route: "/schemes",
    title: {
      en: "3. Check Government Scheme Eligibility",
      te: "3. ప్రభుత్వ పథకాల అర్హతను తనిఖీ చేయండి",
      hi: "3. सरकारी योजना की पात्रता जांचें",
    },
    description: {
      en: "Browse 21 Central and Andhra Pradesh welfare schemes and use our step-by-step deterministic checker. Unknown answers can always be skipped without guessing.",
      te: "21 కేంద్ర మరియు ఆంధ్రప్రదేశ్ సంక్షేమ పథకాలను చూసి దశల వారీగా అర్హత తనిఖీ చేయండి. తెలియని ప్రశ్నలను దాటవేయవచ్చు; ఆధార్ లేదా బ్యాంక్ నంబర్లు అవసరం లేదు.",
      hi: "21 केंद्र और आंध्र प्रदेश की कल्याणकारी योजनाएं देखें और क्रमबद्ध पात्रता जांच करें। अनजान प्रश्न छोड़े जा सकते हैं और आधार/बैंक नंबर कभी नहीं मांगे जाते।",
    },
    tip: {
      en: "Use Personalized Scheme Discovery on /schemes to compare matching schemes in 4 short steps.",
      te: "సరిపోయే పథకాలను 4 సులభమైన దశల్లో కనుగొనడానికి /schemes పేజీలోని వ్యక్తిగత సిఫార్సును ఉపయోగించండి.",
      hi: "4 सरल चरणों में उपयुक्त योजनाएं खोजने के लिए /schemes पर व्यक्तिगत योजना खोज का उपयोग करें।",
    },
  },
  {
    id: "results-safety",
    route: "/alerts",
    title: {
      en: "4. Understand Results & Safety Warnings",
      te: "4. ఫలితాలు & భద్రతా హెచ్చరికలను అర్థం చేసుకోండి",
      hi: "4. परिणाम और सुरक्षा चेतावनियाँ समझें",
    },
    description: {
      en: "Every outcome shows its official .gov.in source, verification badge, risk score (not scam probability), and highlighted risky words. Check Fraud Alerts for confirmed scam warnings.",
      te: "ప్రతి ఫలితం అధికారిక .gov.in మూలం, ధృవీకరణ బ్యాడ్జ్, రిస్క్ స్కోర్ మరియు ప్రమాదకర పదాలను చూపుతుంది. నిర్ధారిత మోసం హెచ్చరికల కోసం మోసం హెచ్చరికల పేజీని చూడండి.",
      hi: "हर परिणाम आधिकारिक .gov.in स्रोत, सत्यापन बैज, जोखिम स्कोर और संदिग्ध शब्द दिखाता है। पुष्ट धोखाधड़ी चेतावनियों के लिए धोखाधड़ी अलर्ट पृष्ठ देखें।",
    },
    tip: {
      en: "Rules marked NEEDS_REVIEW never produce a false ELIGIBLE approval, and informational results never guarantee government approval.",
      te: "NEEDS_REVIEW నియమాలు ఉన్నప్పుడు తప్పుడు ఆమోదం ఎప్పుడూ చూపబడదు.",
      hi: "NEEDS_REVIEW नियमों के साथ कभी भी झूठा ELIGIBLE निर्णय नहीं दिखाया जाता।",
    },
  },
  {
    id: "voice-output",
    route: "/assistant",
    title: {
      en: "5. Listen Aloud Using Voice Output",
      te: "5. వాయిస్ అవుట్‌పుట్ ద్వారా ఫలితాలను వినండి",
      hi: "5. वॉइस आउटपुट से परिणाम सुनें",
    },
    description: {
      en: "Press Listen on Verification verdicts, Eligibility results, Fraud Alerts, or AI Assistant answers to hear summaries spoken in English, Telugu, or Hindi—with Pause, Resume, Stop, and Replay controls.",
      te: "సందేశ తనిఖీ, అర్హత ఫలితాలు, మోసం హెచ్చరికలు లేదా AI సహాయక సమాధానాలను ఇంగ్లీష్, తెలుగు లేదా హిందీలో వినడానికి 'వినండి' నొక్కండి (ఆపండి, కొనసాగించండి, మళ్ళీ వినండి).",
      hi: "संदेश जांच, पात्रता परिणाम, धोखाधड़ी अलर्ट या AI सहायक उत्तरों को अंग्रेज़ी, तेलुगु या हिन्दी में सुनने के लिए 'सुनें' दबाएं (रोकें, जारी रखें, फिर से सुनें)।",
    },
    tip: {
      en: "If your device lacks a language voice pack, readable text always stays visible. You can replay this guide anytime using Guide in the top bar.",
      te: "పరికరంలో వాయిస్ ప్యాక్ లేకపోయినా స్పష్టమైన వచనం ఎప్పుడూ కనిపిస్తుంది. పై బార్‌లోని 'మార్గదర్శి'తో ఈ గైడ్‌ను మళ్ళీ చూడవచ్చు.",
      hi: "यदि डिवाइस में वॉइस पैक न हो, तब भी पढ़ने योग्य पाठ हमेशा दिखता है। शीर्ष बार के 'मार्गदर्शिका' से यह गाइड फिर से देख सकते हैं।",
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
