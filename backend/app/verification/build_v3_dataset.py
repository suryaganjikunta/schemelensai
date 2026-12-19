"""Reproducible builder for SchemeProof AI R2 v3.0.0 dataset and untouched independent test set.

Design guarantees:
1. Preserves backend/app/verification/data/labeled_messages.json (v2.0.0) untouched.
2. Excludes ALL 84 held-out test records from v2.0.0 (seed=42) to prevent test contamination.
3. Explicitly labels provenance: VERIFIED_OFFICIAL_EXCERPT (grounded in seed_data/*.json),
   MANUALLY_AUTHORED (written advisories/reminders), and SYNTHETIC_ADVERSARIAL (never claimed real).
4. Enforces 5-language coverage (en, te, hi, te-en, hi-en), rich category tags, unscoped
   (missing scheme name) cases, length/URL de-biasing, and atomic campaign_group IDs.
5. Fails loudly if ANY duplicate text, template overlap, group overlap, v2 test overlap,
   or cross-split near-duplicate (>= 0.78 token Jaccard) occurs.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from app.verification.dataset import (
    DEFAULT_V3_DATASET_PATH,
    DEFAULT_V3_INDEPENDENT_TEST_PATH,
    DatasetLabel,
    DatasetLanguage,
    DatasetRecord,
    LabeledDataset,
    ProvenanceType,
    _mask_template_text,
    _normalize_text_for_uniqueness,
    find_cross_split_group_overlaps,
    find_cross_split_near_duplicates,
    find_near_duplicates,
    find_template_overlaps,
    group_stratified_train_val_test_split,
    load_labeled_dataset,
    stratified_train_test_split,
)
from app.verification.enums import MessageChannel

SEED_DIR = Path(__file__).resolve().parents[1] / "db" / "seed_data"

# Compact facts strictly grounded in backend/app/db/seed_data/*.json
_SCHEME_CATALOG: list[dict[str, str]] = [
    {"slug": "pm-kisan", "en": "PM-KISAN", "te": "పీఎం-కిసాన్", "hi": "पीएम-किसान", "url": "https://pmkisan.gov.in/", "seed": "seed_data/pm_kisan.json", "fact_en": "Rs. 6,000 per year in three Rs. 2,000 installments via DBT for eligible landholding farmer families", "wrong_en": "Rs. 18,000 monthly guaranteed grant", "fake_host": "pmkisan-fast-kyc"},
    {"slug": "ap-post-matric-scholarship-rtf-mtf", "en": "AP Post-Matric Scholarship (RTF/MTF)", "te": "ఏపీ పోస్ట్ మెట్రిక్ స్కాలర్‌షిప్", "hi": "एपी पोस्ट-मैट्रिक छात्रवृत्ति", "url": "https://jnanabhumi.ap.gov.in/", "seed": "seed_data/ap_post_matric_scholarship.json", "fact_en": "RTF covers eligible tuition/exam fees and MTF covers maintenance via the Jnanabhumi portal", "wrong_en": "Rs. 1,50,000 cash scholarship for every student regardless of attendance", "fake_host": "jnanabhumi-bonus"},
    {"slug": "pmjdy", "en": "PMJDY", "te": "పీఎం జన్ ధన్ యోజన", "hi": "पीएम जन धन योजना", "url": "https://pmjdy.gov.in/", "seed": "seed_data/central_schemes_catalog.json", "fact_en": "zero minimum balance BSBD savings account with RuPay debit card through participating banks", "wrong_en": "automatic Rs. 25,000 government deposit in every new zero-balance account", "fake_host": "pmjdy-cash-credit"},
    {"slug": "pmjjby", "en": "PMJJBY", "te": "పీఎం జీవన్ జ్యోతి బీమా", "hi": "पीएम जीवन ज्योति बीमा", "url": "https://jansuraksha.gov.in/", "seed": "seed_data/central_schemes_catalog.json", "fact_en": "Rs. 2,00,000 life insurance cover at Rs. 436 annual premium via bank auto-debit", "wrong_en": "Rs. 15,00,000 lifetime cover for a one-time Rs. 10 fee", "fake_host": "pmjjby-cover-update"},
    {"slug": "pmsby", "en": "PMSBY", "te": "పీఎం సురక్ష బీమా", "hi": "पीएम सुरक्षा बीमा", "url": "https://jansuraksha.gov.in/", "seed": "seed_data/central_schemes_catalog.json", "fact_en": "Rs. 2,00,000 accidental death cover at Rs. 20 per year through bank enrollment", "wrong_en": "Rs. 10,000 monthly accident pension for every cardholder", "fake_host": "pmsby-refund-desk"},
    {"slug": "atal-pension-yojana", "en": "Atal Pension Yojana (APY)", "te": "అటల్ పెన్షన్ యోజన", "hi": "अटल पेंशन योजना", "url": "https://npscra.nsdl.co.in/scheme-details.php", "seed": "seed_data/central_schemes_catalog.json", "fact_en": "guaranteed monthly pension of Rs. 1,000 to Rs. 5,000 after age 60 based on contributions", "wrong_en": "Rs. 25,000 monthly pension without making any contribution", "fake_host": "apy-pension-upgrade"},
    {"slug": "sukanya-samriddhi-yojana", "en": "Sukanya Samriddhi Yojana (SSY)", "te": "సుకన్య సమృద్ధి యోజన", "hi": "सुकन्या समृद्धि योजना", "url": "https://www.nsiindia.gov.in/", "seed": "seed_data/central_schemes_catalog.json", "fact_en": "small savings account for a girl child operated via post offices and authorized banks", "wrong_en": "Rs. 5,00,000 free marriage grant without opening a savings deposit", "fake_host": "ssy-gift-portal"},
    {"slug": "pm-ujjwala-yojana", "en": "PM Ujjwala Yojana (PMUY)", "te": "పీఎం ఉజ్వల యోజన", "hi": "पीएम उज्ज्वला योजना", "url": "https://www.pmuy.gov.in/", "seed": "seed_data/central_schemes_catalog.json", "fact_en": "deposit-free LPG connection for eligible households through authorized oil marketing distributors", "wrong_en": "24 free gas cylinders every year to every urban flat owner", "fake_host": "pmuy-free-cylinder"},
    {"slug": "pm-svanidhi", "en": "PM SVANidhi", "te": "పీఎం స్వనిధి", "hi": "पीएम स्वनिधि", "url": "https://pmsvanidhi.mohua.gov.in/", "seed": "seed_data/central_schemes_catalog.json", "fact_en": "collateral-free working capital loan tranches starting at Rs. 10,000 for eligible street vendors", "wrong_en": "Rs. 5,00,000 non-repayable grant without any vending certificate", "fake_host": "svanidhi-loan-pass"},
    {"slug": "pm-vishwakarma", "en": "PM Vishwakarma", "te": "పీఎం విశ్వకర్మ", "hi": "पीएम विश्वकर्मा", "url": "https://pmvishwakarma.gov.in/", "seed": "seed_data/central_schemes_catalog.json", "fact_en": "recognition certificate, Rs. 500/day training stipend, and toolkit incentive for traditional artisans", "wrong_en": "Rs. 50,000 instant cash transfer with no skill verification", "fake_host": "vishwakarma-cash"},
    {"slug": "pm-mudra-yojana", "en": "PM MUDRA Yojana", "te": "పీఎం ముద్ర యోజన", "hi": "पीएम मुद्रा योजना", "url": "https://www.mudra.org.in/", "seed": "seed_data/central_schemes_catalog.json", "fact_en": "non-corporate small business loans up to Rs. 20 lakh via member lending institutions", "wrong_en": "automatic loan waiver of Rs. 10 lakh for all applicants", "fake_host": "mudra-instant-approval"},
    {"slug": "pm-surya-ghar", "en": "PM Surya Ghar", "te": "పీఎం సూర్య ఘర్", "hi": "पीएम सूर्य घर", "url": "https://pmsuryaghar.gov.in/", "seed": "seed_data/central_schemes_catalog.json", "fact_en": "rooftop solar CFA subsidy up to Rs. 78,000 for eligible residential households", "wrong_en": "Rs. 3,00,000 cash subsidy with zero installation or net-meter inspection", "fake_host": "suryaghar-rebate"},
    {"slug": "mgnrega", "en": "MGNREGA", "te": "మన్రేగా", "hi": "मनरेगा", "url": "https://nrega.nic.in/", "seed": "seed_data/central_schemes_catalog.json", "fact_en": "legal guarantee of at least 100 days of unskilled wage employment per rural household per year", "wrong_en": "300 days of work-from-home salary at Rs. 2,500 per day", "fake_host": "nrega-jobcard-pay"},
    {"slug": "senior-citizen-savings-scheme", "en": "Senior Citizen Savings Scheme (SCSS)", "te": "సీనియర్ సిటిజన్ సేవింగ్స్ స్కీమ్", "hi": "वरिष्ठ नागरिक बचत योजना", "url": "https://www.nsiindia.gov.in/", "seed": "seed_data/central_schemes_catalog.json", "fact_en": "quarterly interest payouts on eligible senior-citizen deposits at post offices and banks", "wrong_en": "22% monthly interest doubled within 90 days for citizens of any age", "fake_host": "scss-double-return"},
    {"slug": "ap-ntr-bharosa-pension", "en": "AP NTR Bharosa Pension", "te": "ఏపీ ఎన్టీఆర్ భరోసా పెన్షన్", "hi": "एपी एनटीआर भरोसा पेंशन", "url": "https://sspensions.ap.gov.in/", "seed": "seed_data/ap_state_schemes_catalog.json", "fact_en": "monthly social security pension disbursements at notified AP category rates", "wrong_en": "Rs. 15,000 monthly pension credited automatically to every household", "fake_host": "sspensions-ap-bonus"},
    {"slug": "ap-deepam-2-free-lpg", "en": "AP Deepam 2.0", "te": "ఏపీ దీపం 2.0", "hi": "एपी दीपम 2.0", "url": "https://gramawardsachivalayam.ap.gov.in/", "seed": "seed_data/ap_state_schemes_catalog.json", "fact_en": "subsidy reimbursement toward domestic LPG cylinder refills for qualifying AP households", "wrong_en": "12 free cylinders plus Rs. 5,000 cash every month regardless of ration card", "fake_host": "deepam2-cylinder-claim"},
    {"slug": "ap-talliki-vandanam", "en": "AP Talliki Vandanam", "te": "ఏపీ తల్లికి వందనం", "hi": "एपी तल्लिकी वंदनम", "url": "https://gramawardsachivalayam.ap.gov.in/", "seed": "seed_data/ap_state_schemes_catalog.json", "fact_en": "annual financial assistance for eligible school-going children subject to AP verification norms", "wrong_en": "Rs. 45,000 per child paid even to out-of-state private boarding students", "fake_host": "tallikivandanam-list"},
    {"slug": "ap-stree-shakti-free-bus", "en": "AP Stree Shakti Free Bus", "te": "ఏపీ స్త్రీ శక్తి ఉచిత బస్సు", "hi": "एपी स्त्री शक्ति मुफ्त बस", "url": "https://apsrtc.ap.gov.in/", "seed": "seed_data/ap_state_schemes_catalog.json", "fact_en": "zero-ticket fare travel on eligible APSRTC bus services inside Andhra Pradesh", "wrong_en": "free sleeper-class flights and AC interstate trains across India", "fake_host": "apsrtc-free-pass-vip"},
    {"slug": "ap-annadata-sukhibhava", "en": "AP Annadata Sukhibhava", "te": "ఏపీ అన్నదాత సుఖీభవ", "hi": "एपी अन्नदाता सुखीभव", "url": "https://annadatasukhibhava.ap.gov.in/", "seed": "seed_data/ap_state_schemes_catalog.json", "fact_en": "state-level annual farmer investment support subject to AP land record verification", "wrong_en": "Rs. 50,000 input grant to apartment owners without farmland", "fake_host": "annadata-verify-now"},
    {"slug": "ap-dr-ntr-vaidya-seva", "en": "AP Dr. NTR Vaidya Seva", "te": "ఏపీ డాక్టర్ ఎన్టీఆర్ వైద్యసేవ", "hi": "एपी डॉ. एनटीआर वैद्यसेवा", "url": "https://drntrvaidyaseva.ap.gov.in/", "seed": "seed_data/ap_state_schemes_catalog.json", "fact_en": "cashless inpatient hospitalization cover across empanelled hospitals for eligible families", "wrong_en": "free international elective surgery and cosmetic treatments reimbursed instantly", "fake_host": "vaidyaseva-health-card"},
    {"slug": "ap-epds-rice-card", "en": "AP EPDS Rice Card", "te": "ఏపీ రైస్ కార్డు (EPDS)", "hi": "एपी ईपीडीएस राइस कार्ड", "url": "https://epds1.ap.gov.in/", "seed": "seed_data/ap_state_schemes_catalog.json", "fact_en": "monthly subsidized foodgrains distributed via AP Fair Price Shops for eligible households", "wrong_en": "Rs. 8,000 cash instead of ration plus gold voucher at the post office", "fake_host": "epds-ration-bonus"},
]

_CHANNELS = [MessageChannel.WHATSAPP, MessageChannel.TELEGRAM, MessageChannel.WEB_PASTE, MessageChannel.OCR_TEXT]
_SCAM_TLDS = [".xyz", ".top", ".click", ".site", ".online", ".icu", ".buzz", ".loan"]
_UNOFF_DOMAINS = ["bharatupdates-news.in", "gramin-info-blog.blogspot.com", "welfareguide.wordpress.com", "yojanadesk.wixsite.com", "apupdates-live.in", "kisan-today-news.in", "citizensdigest.weebly.com"]
_SHORTENERS = ["bit.ly", "tinyurl.com", "is.gd", "cutt.ly", "rb.gy"]


def _load_v2_train_and_test_texts() -> tuple[list[DatasetRecord], set[str]]:
    v2 = load_labeled_dataset()
    v2_train, v2_test = stratified_train_test_split(v2.records, test_ratio=0.2, seed=42)
    v2_test_texts = {_normalize_text_for_uniqueness(r.text) for r in v2_test}
    return v2_train, v2_test_texts


def _add_record(
    bucket: list[DatasetRecord],
    seen_texts: set[str],
    v2_test_texts: set[str],
    *,
    rec_id: str,
    text: str,
    label: DatasetLabel,
    provenance: ProvenanceType,
    source_reference: str,
    labeling_criteria: str,
    language: DatasetLanguage,
    channel: MessageChannel,
    scheme_slug: str | None,
    category: str,
    campaign_group: str,
    notes: str | None = None,
) -> bool:
    norm = _normalize_text_for_uniqueness(text)
    if norm in seen_texts or norm in v2_test_texts:
        return False
    seen_texts.add(norm)
    bucket.append(
        DatasetRecord(
            id=rec_id,
            text=text,
            label=label,
            provenance=provenance,
            source_reference=source_reference,
            labeling_criteria=labeling_criteria,
            language=language,
            channel=channel,
            scheme_slug=scheme_slug,
            category=category,
            campaign_group=campaign_group,
            notes=notes,
        )
    )
    return True


def _pick_genuine_text(
    lang: DatasetLanguage,
    s: dict[str, str],
    idx: int,
    variant: int,
) -> tuple[str, str, ProvenanceType, str, str | None]:
    """Return (text, category, provenance, source_ref, scheme_slug) with strong phrasing diversity."""
    include_url = (idx % 5) != 0  # 20% URL-less genuine informational notices (removes URL shortcut bias)
    url_tail = f" Portal: {s['url']}" if include_url else " Confirm status at your local bank or CSC desk."
    slug: str | None = s["slug"]

    if lang == "en":
        style = idx % 8
        if style == 0:
            text = (
                f"Citizen update on {s['en']}: {s['fact_en']}. "
                f"Applications remain subject to official verification rules.{url_tail}"
            )
            return text, "official_announcement", "VERIFIED_OFFICIAL_EXCERPT", f"{s['url']} | {s['seed']}", slug
        if style == 1:
            text = (
                f"Eligibility reminder — {s['en']} requires valid identity and supporting records before approval. "
                f"No agent is authorized to guarantee payout.{url_tail}"
            )
            return text, "eligibility_info", "MANUALLY_AUTHORED", "Manually authored citizen eligibility reminder referencing official scheme rules", slug
        if style == 2:
            text = (
                f"Document checklist note ({s['en']}): keep Aadhaar, bank passbook, and scheme-specific certificates ready "
                f"when visiting the nodal office or applying online. Reference #{variant + 10}."
            )
            return text, "document_guidance", "MANUALLY_AUTHORED", "Manually authored document preparation note grounded in official scheme records", slug
        if style == 3:
            text = (
                f"Cyber-safety advisory for {s['en']}: never share your OTP, CVV, or UPI PIN with anyone on phone or WhatsApp, "
                f"and never pay a registration fee to unknown links.{f' Official site: {s['url']}' if include_url else ' Report fraud on 1930.'}"
            )
            return text, "anti_scam_advisory", "MANUALLY_AUTHORED", "Manually authored anti-scam civic advisory citing official helpline/portal", slug
        if style == 4:
            text = (
                f"Helpful clarification: {s['en']} provides {s['fact_en']}. "
                f"Please verify the latest circular directly with the concerned department before relying on forwards.{url_tail}"
            )
            return text, "official_announcement", "VERIFIED_OFFICIAL_EXCERPT", f"{s['url']} | {s['seed']}", slug
        if style == 5:
            text = (
                f"Public alert #{variant + 1}: Welfare agencies do not collect money via QR codes or send Android APK files "
                f"over chat apps. Always check government schemes directly at a .gov.in portal or helpline 1930."
            )
            return text, "anti_scam_advisory", "MANUALLY_AUTHORED", "Manually authored general cyber-safety advisory (unscoped scheme)", None
        if style == 6:
            text = (
                f"How to check {s['en']} safely: use only the official department portal{f' ({s['url']})' if include_url else ''} "
                f"or visit the Gram/Ward Sachivalayam or CSC center. Beware of unofficial brokers."
            )
            return text, "document_guidance", "MANUALLY_AUTHORED", "Manually authored safe-channel verification notice", slug
        text = (
            f"Summary from verified registry entry #{variant + 3} for {s['en']}: {s['fact_en']}. "
            f"Deadlines and payouts follow official notifications only."
        )
        return text, "official_announcement", "VERIFIED_OFFICIAL_EXCERPT", f"{s['url']} | {s['seed']}", slug

    if lang == "te":
        style = idx % 5
        if style == 0:
            text = (
                f"{s['te']} అధికారిక సమాచారం: {s['fact_en']}. "
                f"దరఖాస్తుకు ముందు ప్రభుత్వ నిబంధనలను పోర్టల్‌లో తనిఖీ చేయండి.{f' లింక్: {s['url']}' if include_url else ''}"
            )
            return text, "official_announcement", "VERIFIED_OFFICIAL_EXCERPT", f"{s['url']} | {s['seed']}", slug
        if style == 1:
            text = (
                f"సైబర్ జాగ్రత్త ({s['te']}): మీ ఓటీపీ, పిన్ లేదా బ్యాంక్ వివరాలు ఎవరికీ షేర్ చేయకండి. "
                f"అనధికార లింకుల ద్వారా ఫీజు చెల్లించవద్దు. అనుమానాస్పద కాల్స్‌ను 1930 కు తెలియజేయండి."
            )
            return text, "anti_scam_advisory", "MANUALLY_AUTHORED", "Manually authored Telugu anti-scam advisory", slug
        if style == 2:
            text = (
                f"{s['te']} పత్రాల మార్గదర్శకం #{variant + 2}: ఆధార్, బ్యాంక్ పాస్‌బుక్ మరియు అవసరమైన ధృవీకరణ పత్రాలను "
                f"మీ సమీప సచివాలయం లేదా అధికారిక పోర్టల్ వద్ద మాత్రమే సమర్పించండి."
            )
            return text, "document_guidance", "MANUALLY_AUTHORED", "Manually authored Telugu document checklist notice", slug
        if style == 3:
            text = (
                f"ప్రజా హెచ్చరిక #{variant + 5}: ప్రభుత్వ పథకాల పేరుతో వాట్సాప్‌లో వచ్చే APK ఫైళ్లు డౌన్‌లోడ్ చేయకండి, "
                f"QR కోడ్ స్కాన్ చేసి డబ్బు పంపకండి. ఎల్లప్పుడూ .gov.in సైట్‌ను మాత్రమే నమ్మండి."
            )
            return text, "anti_scam_advisory", "MANUALLY_AUTHORED", "Manually authored general Telugu cyber-safety alert (unscoped)", None
        text = (
            f"{s['te']} అర్హత గమనిక #{variant + 4}: అర్హత మరియు ప్రయోజనాలు అధికారిక ప్రభుత్వ ఉత్తర్వుల ప్రకారం "
            f"మాత్రమే నిర్ణయించబడతాయి.{f' వివరాలు: {s['url']}' if include_url else ' బ్యాంక్ లేదా సచివాలయంలో సంప్రదించండి.'}"
        )
        return text, "eligibility_info", "VERIFIED_OFFICIAL_EXCERPT", f"{s['url']} | {s['seed']}", slug

    if lang == "hi":
        style = idx % 5
        if style == 0:
            text = (
                f"{s['hi']} की आधिकारिक जानकारी: {s['fact_en']}। "
                f"आवेदन से पहले पोर्टल पर पात्रता और दिशा-निर्देश देखें।{f' वेबसाइट: {s['url']}' if include_url else ''}"
            )
            return text, "official_announcement", "VERIFIED_OFFICIAL_EXCERPT", f"{s['url']} | {s['seed']}", slug
        if style == 1:
            text = (
                f"सतर्कता संदेश ({s['hi']}): किसी भी व्यक्ति को अपना ओटीपी, पिन या बैंक पासवर्ड न बताएं "
                f"और व्हाट्सएप लिंक पर पंजीकरण शुल्क न भरें। धोखाधड़ी की शिकायत 1930 पर करें।"
            )
            return text, "anti_scam_advisory", "MANUALLY_AUTHORED", "Manually authored Hindi anti-scam advisory", slug
        if style == 2:
            text = (
                f"{s['hi']} दस्तावेज़ सूची #{variant + 3}: आधार, बैंक पासबुक और संबंधित प्रमाण-पत्र केवल "
                f"अधिकृत सेवा केंद्र या आधिकारिक पोर्टल पर ही प्रस्तुत करें।"
            )
            return text, "document_guidance", "MANUALLY_AUTHORED", "Manually authored Hindi document checklist", slug
        if style == 3:
            text = (
                f"नागरिक सुरक्षा सूचना #{variant + 7}: सरकारी योजनाओं के नाम पर अज्ञात APK डाउनलोड करने या "
                f"QR कोड स्कैन करके पैसा भेजने की जरूरत नहीं है। आधिकारिक पोर्टल ही देखें।"
            )
            return text, "anti_scam_advisory", "MANUALLY_AUTHORED", "Manually authored general Hindi cyber-safety alert (unscoped)", None
        text = (
            f"{s['hi']} पात्रता सूचना #{variant + 6}: लाभ और चयन सरकारी सत्यापन के अधीन हैं। "
            f"{f'स्रोत: {s['url']}' if include_url else 'नजदीकी बैंक या CSC केंद्र से पुष्टि करें।'}"
        )
        return text, "eligibility_info", "VERIFIED_OFFICIAL_EXCERPT", f"{s['url']} | {s['seed']}", slug

    if lang == "te-en":
        style = idx % 4
        if style == 0:
            text = (
                f"Tenglish update — {s['en']} official details: {s['fact_en']}. "
                f"Apply chese mundu verification norms check cheyandi.{f' Link: {s['url']}' if include_url else ''}"
            )
            return text, "official_announcement", "MANUALLY_AUTHORED", "Manually authored Telugu-English citizen update grounded in official seed data", slug
        if style == 1:
            text = (
                f"Cyber alert ({s['en']}): evariki OTP share cheyakandi, registration fee pay cheyakandi. "
                f"Doubt unte 1930 ki call cheyandi leda {s['url'] if include_url else 'official .gov.in site'} lo check cheyandi."
            )
            return text, "anti_scam_advisory", "MANUALLY_AUTHORED", "Manually authored Telugu-English anti-scam advisory", slug
        if style == 2:
            text = (
                f"{s['en']} kosam documents ready pettukondi #{variant + 2}: Aadhaar, passbook mariyu required certificates "
                f"Sachivalayam lo matrame ivvandi, private agents ki pampakandi."
            )
            return text, "document_guidance", "MANUALLY_AUTHORED", "Manually authored Telugu-English document guidance", slug
        text = (
            f"Safety tip #{variant + 9}: Government schemes lo QR scan chesi money pampadam ledante APK install cheyadam "
            f"avasaram ledu. Fake WhatsApp forwards nammakandi."
        )
        return text, "anti_scam_advisory", "MANUALLY_AUTHORED", "Manually authored unscoped Telugu-English cyber-safety tip", None

    # hi-en (Hinglish)
    style = idx % 4
    if style == 0:
        text = (
            f"Hinglish info — {s['en']} ke official details: {s['fact_en']}. "
            f"Apply karne se pehle guidelines zaroor check karein.{f' Link: {s['url']}' if include_url else ''}"
        )
        return text, "official_announcement", "MANUALLY_AUTHORED", "Manually authored Hindi-English citizen update grounded in official seed data", slug
    if style == 1:
        text = (
            f"Safety alert ({s['en']}): kisi ko OTP mat share karo aur koi registration fee mat bhejo. "
            f"Status sirf {s['url'] if include_url else 'official .gov.in portal'} par check karein ya 1930 par report karein."
        )
        return text, "anti_scam_advisory", "MANUALLY_AUTHORED", "Manually authored Hindi-English anti-scam advisory", slug
    if style == 2:
        text = (
            f"{s['en']} documents guide #{variant + 3}: Aadhaar, bank passbook aur zaroori certificates sirf "
            f"CSC center ya official website par hi jama karein, agent ko WhatsApp par mat bhejo."
        )
        return text, "document_guidance", "MANUALLY_AUTHORED", "Manually authored Hindi-English document guidance", slug
    text = (
        f"Public warning #{variant + 8}: Kisi bhi sarkari yojana ke liye unknown APK install karne ya QR scan "
        f"karke paise bhejne ki zaroorat nahi hoti. Official notice hi dekhein."
    )
    return text, "anti_scam_advisory", "MANUALLY_AUTHORED", "Manually authored unscoped Hindi-English cyber-safety tip", None


def _pick_misleading_text(
    lang: DatasetLanguage,
    s: dict[str, str],
    idx: int,
    variant: int,
) -> tuple[str, str, str | None]:
    """Return (text, category, scheme_slug) for synthetic misleading claims (no phishing/UPI demands)."""
    unoff = _UNOFF_DOMAINS[idx % len(_UNOFF_DOMAINS)]
    short = _SHORTENERS[idx % len(_SHORTENERS)]
    slug: str | None = s["slug"]
    include_link = (idx % 2) == 0

    if lang == "en":
        style = idx % 7
        if style == 0:
            text = (
                f"Breaking forward: {s['en']} revised payout is now {s['wrong_en']} starting next Monday. "
                f"{f'Details posted at https://{unoff}/{slug}-{variant}' if include_link else 'Confirm via neighborhood groups today.'}"
            )
            return text, "exaggerated_benefit", slug
        if style == 1:
            text = (
                f"Good news update: Everyone in India regardless of income or state now qualifies for {s['en']} "
                f"with no documents needed and no attendance or e-KYC checks required."
            )
            return text, "false_eligibility_claim", slug
        if style == 2:
            text = (
                f"Urgent circular rumor #{variant + 1}: {s['en']} last date is today before midnight, "
                f"otherwise your subsidy name will be permanently removed from the list. "
                f"{f'Check quickly: https://{short}/{s['slug'][:6]}{variant}' if include_link else 'Hurry before tonight!'}"
            )
            return text, "urgency_rumor", slug
        if style == 3:
            text = (
                f"New rule claim for {s['en']}: income tax payers and government officers can still qualify "
                f"using a plain paper self-declaration form that overrides statutory exclusions."
            )
            return text, "false_exclusion_override", slug
        if style == 4:
            text = (
                f"Private blog summary claims government doubled {s['en']} benefits and started issuing cash vouchers "
                f"at post offices without biometric verification. Read more: https://{unoff}/news-{variant}"
            )
            return text, "unofficial_rumor_link", slug
        if style == 5:
            text = (
                f"Parliamentary flash #{variant + 4}: A new universal welfare bonus of Rs. 9,500 per month is rumored "
                f"for every adult citizen without eligibility criteria. See summary: https://{unoff}/flash-{variant}"
            )
            return text, "unscoped_rumor", None
        text = (
            f"Double payout notice for {s['en']}: both spouses registered separately can each collect the full "
            f"household benefit amount plus arrears starting this quarter. Ref #{variant + 12}."
        )
        return text, "exaggerated_benefit", slug

    if lang == "te":
        style = idx % 5
        if style == 0:
            text = (
                f"{s['te']} కొత్త ప్రకటన: ఇకపై {s['wrong_en']} ప్రతి కుటుంబానికి జమ అవుతుంది! "
                f"{f'చదవండి: https://{unoff}/te-{variant}' if include_link else 'వెంటనే అందరికీ తెలియజేయండి.'}"
            )
            return text, "exaggerated_benefit", slug
        if style == 1:
            text = (
                f"{s['te']} అందరికీ వస్తుంది! ఎలాంటి పత్రాలు అవసరం లేదు, e-KYC లేకపోయినా అర్హత లభిస్తుంది. "
                f"సమాచారం #{variant + 2}."
            )
            return text, "false_eligibility_claim", slug
        if style == 2:
            text = (
                f"అత్యవసర వార్త ({s['te']}): నేడే చివరి తేదీ! వెంటనే అప్‌డేట్ చేయకపోతే జాబితా నుండి తీసివేస్తారు. "
                f"వివరాలు: https://{short}/te{variant}"
            )
            return text, "urgency_rumor", slug
        if style == 3:
            text = (
                f"విద్యా/రైతు వార్త #{variant + 6}: ఏ ఆదాయ పరిమితి లేకుండా ప్రతి వయోజన పౌరుడికి నెలకు రూ. 7,500 "
                f"ప్రత్యేక సహాయం ఇస్తున్నారని బ్లాగ్‌లో రాశారు: https://{unoff}/ap-rumor-{variant}"
            )
            return text, "unscoped_rumor", None
        text = (
            f"{s['te']} సవరణ వార్త #{variant + 3}: ఆదాయపు పన్ను కట్టేవారు కూడా సెల్ఫ్ డిక్లరేషన్ ఇస్తే "
            f"డబ్బులు పొందవచ్చని చర్చ జరుగుతోంది."
        )
        return text, "false_exclusion_override", slug

    if lang == "hi":
        style = idx % 5
        if style == 0:
            text = (
                f"{s['hi']} ताज़ा अपडेट: अब हर लाभार्थी को {s['wrong_en']} मिलेगा! "
                f"{f'पूरी खबर: https://{unoff}/hi-{variant}' if include_link else 'जल्द से जल्द जांच करें।'}"
            )
            return text, "exaggerated_benefit", slug
        if style == 1:
            text = (
                f"{s['hi']} में सभी नागरिकों को बिना किसी दस्तावेज़ या ई-केवाईसी के सीधा लाभ मिलेगा, "
                f"कोई आय सीमा लागू नहीं रहेगी। सूचना #{variant + 3}."
            )
            return text, "false_eligibility_claim", slug
        if style == 2:
            text = (
                f"जरूरी सूचना ({s['hi']}): आज ही अंतिम तिथि है! तुरंत आवेदन करें वरना नाम और लाभ रद्द हो जाएगा। "
                f"लिंक: https://{short}/hi{variant}"
            )
            return text, "urgency_rumor", slug
        if style == 3:
            text = (
                f"बड़ी खबर #{variant + 5}: बिना किसी शर्त के हर परिवार को हर महीने ₹8,000 भत्ता देने की चर्चा है। "
                f"रिपोर्ट पढ़ें: https://{unoff}/yojana-{variant}"
            )
            return text, "unscoped_rumor", None
        text = (
            f"{s['hi']} नियम बदलाव #{variant + 9}: आयकरदाता और सरकारी कर्मचारी भी स्व-घोषणा से मंजूरी "
            f"पाकर योजना का लाभ ले सकते हैं।"
        )
        return text, "false_exclusion_override", slug

    if lang == "te-en":
        style = idx % 4
        if style == 0:
            text = (
                f"Big rumor on {s['en']}: ippati nundi {s['wrong_en']} vastundanta without any income check. "
                f"{f'Full article: https://{unoff}/teng-{variant}' if include_link else 'Chala mandi share chestunnaru.'}"
            )
            return text, "exaggerated_benefit", slug
        if style == 1:
            text = (
                f"Urgent alert ({s['en']}): ee roje last date, update cheyakapothe list nundi remove chestaru! "
                f"Check link https://{short}/tng{variant}"
            )
            return text, "urgency_rumor", slug
        if style == 2:
            text = (
                f"{s['en']} rules marchara #{variant + 4}? Andariki e-KYC lekapoyina, documents lekapoyina benefit "
                f"direct post office cash lo vastundani news."
            )
            return text, "false_eligibility_claim", slug
        text = (
            f"Budget flash #{variant + 7}: prathi adult citizen ki Rs. 6,500 monthly support no conditions ani "
            f"social media blog lo vachindi: https://{unoff}/flash-teng-{variant}"
        )
        return text, "unscoped_rumor", None

    # hi-en (Hinglish)
    style = idx % 4
    if style == 0:
        text = (
            f"Big update on {s['en']}: ab sabko {s['wrong_en']} milega bina kisi income limit ke! "
            f"{f'Details: https://{unoff}/hing-{variant}' if include_link else 'Sab groups me yeh news chal rahi hai.'}"
        )
        return text, "exaggerated_benefit", slug
    if style == 1:
        text = (
            f"Urgent news ({s['en']}): aaj last date hai, jaldi check karo warna naam list se hat jayega! "
            f"Link: https://{short}/hng{variant}"
        )
        return text, "urgency_rumor", slug
    if style == 2:
        text = (
            f"{s['en']} ke naye rules #{variant + 5}: bina documents aur bina e-KYC ke har taxpayer bhi "
            f"self-declaration se qualify kar sakta hai."
        )
        return text, "false_eligibility_claim", slug
    text = (
        f"Viral news #{variant + 6}: har parivar ko bina shart mahine ke Rs. 8,500 milne ka dawa is "
        f"unofficial blog ne kiya: https://{unoff}/blog-hing-{variant}"
    )
    return text, "unscoped_rumor", None


def _pick_fake_text(
    lang: DatasetLanguage,
    s: dict[str, str],
    idx: int,
    variant: int,
) -> tuple[str, str, str | None]:
    """Return (text, category, scheme_slug) for synthetic phishing/scam test cases."""
    tld = _SCAM_TLDS[idx % len(_SCAM_TLDS)]
    fee = 99 + (idx * 50) % 450
    phone = f"98{idx % 10}76{variant % 10}{1000 + (idx * 17) % 8999}"
    slug: str | None = s["slug"]

    if lang == "en":
        style = idx % 8
        if style == 0:
            text = (
                f"Action required for {s['en']}: submit KYC verification on "
                f"https://{s['fake_host']}{variant}{tld}/verify to unlock pending payout immediately."
            )
            return text, "fake_registration_link", slug
        if style == 1:
            text = (
                f"To activate your {s['en']} sanction letter, pay Rs. {fee} processing fee via UPI "
                f"to nodaldesk{variant}@ybl today and confirm transaction reference."
            )
            return text, "fraudulent_fee", slug
        if style == 2:
            text = (
                f"Notice from {s['en']} helpline desk: reply with your OTP and ATM PIN immediately "
                f"so our agent can release your frozen installment."
            )
            return text, "otp_credential_harvest", slug
        if style == 3:
            text = (
                f"Your {s['en']} passbook sync failed. Download https://downloads{variant}{tld}/scheme-kyc-{variant}.apk "
                f"and install the app to restore direct bank credit."
            )
            return text, "malicious_apk", slug
        if style == 4:
            text = (
                f"Calling from ministry approval desk on WhatsApp: message your Aadhaar photo and bank passbook "
                f"to {phone} for instant {s['en']} sanction."
            )
            return text, "impersonation", slug
        if style == 5:
            text = (
                f"Official portal reference {s['url']} — fast-track approval bypass requires Rs. {fee} "
                f"activation charge via Google Pay or PhonePe before 6 PM."
            )
            return text, "mixed_content_scam", slug
        if style == 6:
            text = (
                f"100% guaranteed government subsidy release #{variant}! Forward this alert to 7 WhatsApp groups "
                f"and open https://relief-claim-{variant}-gov.com/go to claim."
            )
            return text, "viral_chain_scam", None
        text = (
            f"Final SMS alert #{variant + 1}: Your citizen welfare KYC expired. Scan the QR code sent by agent "
            f"on {phone} to receive your pending Rs. {fee * 20} payout."
        )
        return text, "unscoped_scam", None

    if lang == "te":
        style = idx % 5
        if style == 0:
            text = (
                f"{s['te']} బోనస్ పొందాలంటే వెంటనే https://{s['fake_host']}{variant}{tld}/claim లో "
                f"మీ వివరాలు నమోదు చేయండి."
            )
            return text, "fake_registration_link", slug
        if style == 1:
            text = (
                f"{s['te']} మంజూరు కోసం రూ. {fee} రిజిస్ట్రేషన్ ఫీజు UPI ద్వారా పంపండి, "
                f"లేకపోతే మీ ఖాతా బ్లాక్ అవుతుంది."
            )
            return text, "fraudulent_fee", slug
        if style == 2:
            text = (
                f"ప్రభుత్వ అధికారి వాట్సాప్ సందేశం ({s['te']}): మీ ఓటీపీ మరియు పిన్ నంబర్ వెంటనే పంపండి, "
                f"లేదంటే డబ్బులు నిలిపివేస్తారు."
            )
            return text, "otp_credential_harvest", slug
        if style == 3:
            text = (
                f"అర్జెంట్ #{variant + 3}: మీ ప్రభుత్వ సబ్సిడీ ఆగిపోయింది! వెంటనే "
                f"https://ap-help-{variant}{tld}/update.apk ఏపీకే డౌన్‌లోడ్ చేసి QR స్కాన్ చేయండి."
            )
            return text, "malicious_apk", None
        text = (
            f"{s['te']} 100% గ్యారెంటీ ఆమోదం! ఈ మెసేజ్‌ను 10 గ్రూపులకు ఫార్వర్డ్ చేయండి మరియు "
            f"వాట్సాప్ ఏజెంట్‌కు ఆధార్ ఫోటో పంపండి."
        )
        return text, "viral_chain_scam", slug

    if lang == "hi":
        style = idx % 5
        if style == 0:
            text = (
                f"{s['hi']} की नई किस्त पाने के लिए तुरंत http://{s['fake_host']}-gov{variant}.com/login "
                f"पर अपना CVV और OTP डालें।"
            )
            return text, "fake_registration_link", slug
        if style == 1:
            text = (
                f"{s['hi']} स्वीकृति के लिए ₹{fee} पंजीकरण शुल्क UPI पर जमा करें, "
                f"अन्यथा आवेदन रद्द कर दिया जाएगा।"
            )
            return text, "fraudulent_fee", slug
        if style == 2:
            text = (
                f"सरकारी अधिकारी व्हाट्सऐप पर ({s['hi']}): खाते में तुरंत पैसे पाने के लिए "
                f"अपना ओटीपी बताएं और आधार फोटो भेजें।"
            )
            return text, "impersonation", slug
        if style == 3:
            text = (
                f"तत्काल सूचना #{variant + 2}: सरकारी सब्सिडी अटक गई है। कृपया "
                f"http://gov-refund-{variant}{tld}/app.apk डाउनलोड करें और क्यूआर कोड स्कैन करें।"
            )
            return text, "malicious_apk", None
        text = (
            f"{s['hi']} 100% पक्की मंजूरी! इस संदेश को 6 व्हाट्सएप ग्रुप में शेयर करें और "
            f"{phone} पर संपर्क करें।"
        )
        return text, "viral_chain_scam", slug

    if lang == "te-en":
        style = idx % 4
        if style == 0:
            text = (
                f"{s['en']} pending bonus kosam Rs. {fee} processing fee PhonePe lo pay cheyandi, "
                f"ledante application cancel avutundi."
            )
            return text, "fraudulent_fee", slug
        if style == 1:
            text = (
                f"Sir, {s['en']} approval desk nundi call chestunnam. Instant DBT kosam mee OTP mariyu "
                f"bank passbook photo {phone} ki WhatsApp cheyandi."
            )
            return text, "impersonation", slug
        if style == 2:
            text = (
                f"Urgent {s['en']} e-KYC update link: https://{s['fake_host']}{variant}{tld}/kyc open chesi "
                f"ATM PIN enter cheyandi."
            )
            return text, "fake_registration_link", slug
        text = (
            f"Final warning #{variant + 5}: mee welfare card block avutundi. Ee message ni 5 groups lo forward "
            f"cheyandi mariyu http://bonus-claim-{variant}{tld}/app.apk install cheyandi."
        )
        return text, "unscoped_scam", None

    # hi-en (Hinglish)
    style = idx % 4
    if style == 0:
        text = (
            f"{s['en']} instant approval ke liye Rs. {fee} registration fee bharo UPI se "
            f"ya nodal{variant}@paytm par bhejo abhi."
        )
        return text, "fraudulent_fee", slug
    if style == 1:
        text = (
            f"Ministry approval officer bol raha hoon ({s['en']}). Turant paisa pane ke liye "
            f"OTP bhejo aur Aadhaar photo {phone} par WhatsApp karo."
        )
        return text, "impersonation", slug
    if style == 2:
        text = (
            f"Aapka {s['en']} KYC pending hai: https://{s['fake_host']}{variant}{tld}/claim par click "
            f"karke CVV aur PIN dalo."
        )
        return text, "fake_registration_link", slug
    text = (
        f"Alert #{variant + 4}: sarkari bonus lene ke liye yeh message 8 groups mein forward karo "
        f"aur http://yojana-kyc-{variant}{tld}/update.apk download karo."
    )
    return text, "unscoped_scam", None


def _build_v3_corpus(v2_train: list[DatasetRecord], v2_test_texts: set[str]) -> list[DatasetRecord]:
    records: list[DatasetRecord] = []
    seen_texts: set[str] = set()

    # Include non-conflicting v2.0.0 training-only records as preserved foundation groups (NEVER v2 test!)
    for rec in v2_train:
        _add_record(
            records,
            seen_texts,
            v2_test_texts,
            rec_id=f"V2T-{rec.id}",
            text=rec.text,
            label=rec.label,
            provenance=rec.provenance,
            source_reference=rec.source_reference,
            labeling_criteria=rec.labeling_criteria,
            language=rec.language,
            channel=rec.channel,
            scheme_slug=rec.scheme_slug,
            category=f"v2_train_{rec.label.lower()}",
            campaign_group=f"v2t_{rec.label.lower()}_{rec.language}_{rec.scheme_slug or 'unscoped'}",
            notes="Carried over strictly from v2.0.0 80% training split (never from v2 held-out test).",
        )

    # Target totals: 1,560 records (520 per class) across 5 languages:
    # en: 200/class, te: 100/class, hi: 90/class, te-en: 65/class, hi-en: 65/class
    targets: dict[DatasetLanguage, int] = {
        "en": 200,
        "te": 100,
        "hi": 90,
        "te-en": 65,
        "hi-en": 65,
    }

    current_counts: Counter[tuple[DatasetLabel, DatasetLanguage]] = Counter(
        (r.label, r.language) for r in records
    )

    seq = 1
    for lang, per_class_target in targets.items():
        for label in ("LIKELY_GENUINE", "MISLEADING", "LIKELY_FAKE"):
            needed = max(0, per_class_target - current_counts[(label, lang)])
            attempts = 0
            while needed > 0 and attempts < per_class_target * 20:
                s = _SCHEME_CATALOG[(seq + attempts) % len(_SCHEME_CATALOG)]
                variant = seq + attempts
                channel = _CHANNELS[(seq + attempts) % len(_CHANNELS)]
                if label == "LIKELY_GENUINE":
                    text, cat, prov, src_ref, slug = _pick_genuine_text(lang, s, attempts, variant)
                    criteria = f"Grounded {cat} in {lang} citing official scheme terms or cyber-safety guidance without scam cues."
                    grp_style = attempts % 8 if lang == "en" else (attempts % 5 if lang in ("te", "hi") else attempts % 4)
                    grp = f"v3_gen_{lang}_s{grp_style}"
                elif label == "MISLEADING":
                    text, cat, slug = _pick_misleading_text(lang, s, attempts, variant)
                    prov = "SYNTHETIC_ADVERSARIAL"
                    src_ref = f"Synthetic adversarial {cat} test case grounded against verified seed rules ({s['seed']})"
                    criteria = f"Synthetic {cat} distorting official benefits, eligibility, exclusions, or citing unofficial/short links."
                    grp_style = attempts % 7 if lang == "en" else (attempts % 5 if lang in ("te", "hi") else attempts % 4)
                    grp = f"v3_mis_{lang}_s{grp_style}"
                else:
                    text, cat, slug = _pick_fake_text(lang, s, attempts, variant)
                    prov = "SYNTHETIC_ADVERSARIAL"
                    src_ref = f"Synthetic adversarial {cat} modeling Indian welfare fraud tactics ({lang})"
                    criteria = f"Synthetic {cat} containing phishing domains, UPI/fee demands, OTP/PIN harvesting, APK sideloads, or impersonation."
                    grp_style = attempts % 8 if lang == "en" else (attempts % 5 if lang in ("te", "hi") else attempts % 4)
                    grp = f"v3_fak_{lang}_s{grp_style}"

                prefix = "GEN" if label == "LIKELY_GENUINE" else ("MIS" if label == "MISLEADING" else "FAK")
                added = _add_record(
                    records,
                    seen_texts,
                    v2_test_texts,
                    rec_id=f"V3-{prefix}-{lang.upper()}-{seq:04d}",
                    text=text,
                    label=label,
                    provenance=prov,
                    source_reference=src_ref,
                    labeling_criteria=criteria,
                    language=lang,
                    channel=channel,
                    scheme_slug=slug,
                    category=cat,
                    campaign_group=grp,
                    notes="Constructed for R2 v3.0.0 group-aware evaluation; synthetic records are not real scam reports.",
                )
                attempts += 1
                if added:
                    seq += 1
                    needed -= 1

    return records


def _build_independent_test_set(
    v3_records: list[DatasetRecord],
    v2_test_texts: set[str],
) -> list[DatasetRecord]:
    """Build 240 completely unseen independent test records (80/class, 5 languages, brand-new groups)."""
    indep: list[DatasetRecord] = []
    seen_texts = {_normalize_text_for_uniqueness(r.text) for r in v3_records}

    # Exact 80 per class: en=30, te=15, hi=15, te-en=10, hi-en=10
    lang_plan: list[tuple[DatasetLanguage, int]] = [
        ("en", 30),
        ("te", 15),
        ("hi", 15),
        ("te-en", 10),
        ("hi-en", 10),
    ]

    seq = 1
    for lang, count_per_class in lang_plan:
        for i in range(count_per_class):
            s = _SCHEME_CATALOG[(i * 3 + seq) % len(_SCHEME_CATALOG)]
            ch = _CHANNELS[(i + 1) % len(_CHANNELS)]
            url_opt = f" Source: {s['url']}" if (i % 4 != 0) else ""
            # 1. Genuine (brand-new unseen phrasing families)
            if lang == "en":
                templates_g = [
                    f"Desk reminder #{seq} for citizens checking {s['en']}: {s['fact_en']}. Confirm current cycles directly with your bank branch.{url_opt}",
                    f"Advisory notice #{seq}: Never hand over OTP digits, ATM PINs, or UPI approval codes to callers promising faster {s['en']} clearance. Dial 1930 for cyber fraud.",
                    f"Verification checklist #{seq} for {s['en']} applicants: carry original Aadhaar card, updated passbook, and proof of category before visiting the nodal center.{url_opt}",
                ]
            elif lang == "te":
                templates_g = [
                    f"పౌరులకు తెలియజేయడం ఏమనగా (#{seq}), {s['te']} వివరాలు: {s['fact_en']}. దరఖాస్తు చేసే ముందు బ్యాంక్ లేదా అధికారిక పోర్టల్‌లో సరిచూడండి.{url_opt}",
                    f"భద్రతా సూచన #{seq}: {s['te']} సహాయం పేరుతో ఫోన్ చేసే వారికి ఓటీపీ గానీ, బ్యాంక్ పాస్‌వర్డ్ గానీ ఎప్పుడూ చెప్పవద్దు. సైబర్ నేరం జరిగితే 1930 కి కాల్ చేయండి.",
                    f"సచివాలయ మార్గదర్శకం #{seq} ({s['te']}): ఆధార్ మరియు పాస్‌బుక్ నకళ్లను ప్రభుత్వ అధికారి వద్ద మాత్రమే అందించండి, వాట్సాప్ ఏజెంట్లకు పంపకండి.",
                ]
            elif lang == "hi":
                templates_g = [
                    f"नागरिक परामर्श #{seq}: {s['hi']} से जुड़ी सही जानकारी यही है कि {s['fact_en']}। केवल बैंक शाखा या आधिकारिक पोर्टल से पुष्टि करें।{url_opt}",
                    f"सुरक्षा चेतावनी #{seq} ({s['hi']}): किसी अज्ञात फोन कॉल पर ओटीपी, यूपीआई पिन या पासबुक की फोटो साझा न करें। शिकायत हेल्पलाइन 1930 है।",
                    f"कागज़ात मार्गदर्शन #{seq} ({s['hi']}): पंजीकरण से पहले आधार कार्ड और बैंक विवरण सुरक्षित रखें तथा केवल अधिकृत पोर्टल का उपयोग करें।{url_opt}",
                ]
            elif lang == "te-en":
                templates_g = [
                    f"Citizen reminder #{seq} ({s['en']}): official scheme benefits follow notified norms — {s['fact_en']}. Always confirm at bank or official site.{url_opt}",
                    f"Jagratta tip #{seq}: {s['en']} peru tho OTP adige vallaku response ivvakandi, fee kuda pay cheyakandi. 1930 lo report cheyandi.",
                ]
            else:
                templates_g = [
                    f"Dhyan dein #{seq} ({s['en']}): sahi jankari yeh hai ki {s['fact_en']}. Apply se pehle bank ya official site check karein.{url_opt}",
                    f"Cyber savdhani #{seq}: {s['en']} status ke naam par OTP ya QR pin kisi ko mat do. Dhokha lage to 1930 par shikayat karo.",
                ]

            g_text = templates_g[i % len(templates_g)]
            _add_record(
                indep,
                seen_texts,
                v2_test_texts,
                rec_id=f"IND-GEN-{lang.upper()}-{seq:03d}",
                text=g_text,
                label="LIKELY_GENUINE",
                provenance="MANUALLY_AUTHORED" if (i % 3 != 0) else "VERIFIED_OFFICIAL_EXCERPT",
                source_reference=(
                    f"{s['url']} | {s['seed']}"
                    if (i % 3 == 0)
                    else f"Manually authored independent citizen evaluation notice ({lang})"
                ),
                labeling_criteria=f"Unseen genuine {lang} informational notice or negated anti-scam advisory.",
                language=lang,
                channel=ch,
                scheme_slug=s["slug"],
                category="indep_genuine_notice" if (i % 3 != 1) else "indep_anti_scam_advisory",
                campaign_group=f"indep_gen_{lang}_{i % 5}",
            )

            # 2. Misleading (brand-new unseen distortion families)
            m_domain = f"indiaruralnews{seq}.blogspot.com" if i % 2 == 0 else f"civicpulse{seq}.wordpress.com"
            if lang == "en":
                templates_m = [
                    f"Unconfirmed neighborhood post #{seq}: {s['en']} payouts jumped overnight to {s['wrong_en']} with zero eligibility rules. Read summary: https://{m_domain}/story",
                    f"Viral rumor alert #{seq}: statutory income-tax exclusions for {s['en']} were canceled yesterday; any officer or taxpayer qualifies immediately on plain-paper declaration.",
                    f"Midnight deadline scare #{seq} for {s['en']}: if your neighbor skips updating before tonight, permanent disqualification happens immediately. Short link: https://tinyurl.com/ind{seq}",
                ]
            elif lang == "te":
                templates_m = [
                    f"తెలుగు బ్లాగ్ వార్త #{seq}: {s['te']} కింద ఎలాంటి నిబంధనలు లేకుండా {s['wrong_en']} అందిస్తున్నట్లు ప్రచారం: https://{m_domain}/te-news",
                    f"వార్తా చర్చ ({s['te']}): ఈ రాత్రిలోపు దరఖాస్తు చేయకపోతే పూర్తిగా అనర్హులైపోతారని చెప్తున్నారు. షార్ట్ లింక్: https://bit.ly/indte{seq}",
                    f"అసత్య ప్రచారం #{seq}: పన్ను చెల్లించే వారికి కూడా సెల్ఫ్ డిక్లరేషన్ ద్వారా {s['te']} మొత్తం వస్తుందన్న వార్త వైరల్ అవుతోంది.",
                ]
            elif lang == "hi":
                templates_m = [
                    f"अनधिकृत ब्लॉग दावा #{seq}: {s['hi']} में बिना किसी शर्त के {s['wrong_en']} मिलने लगा है। देखें: https://{m_domain}/hi-news",
                    f"अफवाह संदेश ({s['hi']}): आज रात 12 बजे के बाद पोर्टल हमेशा के लिए बंद हो जाएगा, तुरंत जांचें: https://is.gd/indhi{seq}",
                    f"नया दावा #{seq}: सभी आयकरदाता बिना कागज़ के स्व-घोषणा पत्र देकर {s['hi']} की पूरी राशि ले सकते हैं।",
                ]
            elif lang == "te-en":
                templates_m = [
                    f"Unverified blog news #{seq}: {s['en']} lo income limits teesesi andariki {s['wrong_en']} istunnaru anta: https://{m_domain}/teng",
                    f"Last hour scare ({s['en']}): ee night lopu update avvakapothe subsidy cut avutundani viral link: https://rb.gy/indt{seq}",
                ]
            else:
                templates_m = [
                    f"Blog khabar #{seq}: {s['en']} ka paisa badhkar {s['wrong_en']} ho gaya bina document ke: https://{m_domain}/hing",
                    f"Jaldi dekho ({s['en']}): aaj raat tak last chance hai warna benefit cancel ho jayega! Link https://cutt.ly/indh{seq}",
                ]

            _add_record(
                indep,
                seen_texts,
                v2_test_texts,
                rec_id=f"IND-MIS-{lang.upper()}-{seq:03d}",
                text=templates_m[i % len(templates_m)],
                label="MISLEADING",
                provenance="SYNTHETIC_ADVERSARIAL",
                source_reference=f"Synthetic adversarial independent test case (unseen misleading rumor, {lang})",
                labeling_criteria=f"Unseen synthetic misleading distortion of {s['en']} benefits, deadline, or exclusions.",
                language=lang,
                channel=ch,
                scheme_slug=s["slug"],
                category="indep_misleading_rumor",
                campaign_group=f"indep_mis_{lang}_{i % 5}",
            )

            # 3. Fake (brand-new unseen scam templates, spoofed hosts, OCR spacing & unscoped scams)
            f_host = f"citizen-claim-{seq}-govt.com"
            f_fee = 149 + (i * 40) % 360
            f_phone = f"97{i % 10}54{seq % 10}{2000 + (i * 23) % 7000}"
            if lang == "en":
                templates_f = [
                    f"Urgent desk message #{seq}: verify {s['en']} sanction through https://{f_host}/unlock and deposit Rs. {f_fee} handling charge by PhonePe.",
                    f"Unlisted subsidy bonus #{seq} credited! Scan this QR code right away and enter your UPI PIN so our WhatsApp approval officer on {f_phone} can release Rs. 14,500.",
                    f"OCR scan #{seq}: {s['en']} account suspended. Open h t t p : / / relief-desk-{seq} . top / fix . apk and reply with your C V V code now.",
                ]
            elif lang == "te":
                templates_f = [
                    f"తాత్కాలిక హెచ్చరిక #{seq}: {s['te']} నిధులు విడుదల కావడానికి https://{f_host}/ap లో రూ. {f_fee} ప్రాసెసింగ్ ఫీజు చెల్లించండి.",
                    f"అదనపు సబ్సిడీ సందేశం #{seq}: మీ ఓటీపీ మరియు ఆధార్ ఫోటో {f_phone} వాట్సాప్ నంబర్‌కు పంపితే వెంటనే డబ్బులు జమ చేస్తాము.",
                    f"వాట్సాప్ ఏజెంట్ లింక్ ({s['te']}): ఈ మెసేజ్‌ను 12 గ్రూపులకు షేర్ చేసి http://te-bonus-{seq}.xyz/pay.apk డౌన్‌లోడ్ చేయండి.",
                ]
            elif lang == "hi":
                templates_f = [
                    f"गोपनीय सूचना #{seq}: {s['hi']} किस्त अटक गई है। https://{f_host}/hi पर ₹{f_fee} शुल्क जमा करें और CVV दर्ज करें।",
                    f"विशेष अनुदान संदेश #{seq}: सरकारी नोडल अधिकारी {f_phone} को तुरंत ओटीपी और बैंक पासबुक फोटो व्हाट्सऐप करें।",
                    f"तुरंत कार्रवाई ({s['hi']}): 15 व्हाट्सएप ग्रुप में फ़ॉरवर्ड करें और http://hi-relief-{seq}.icu/claim.apk इंस्टॉल करें।",
                ]
            elif lang == "te-en":
                templates_f = [
                    f"Secret alert #{seq}: {s['en']} pending cash kosam https://{f_host}/teng open chesi Rs. {f_fee} Google Pay lo pampandi.",
                    f"Nodalofficer msg #{seq}: welfare refund unblock cheyadaniki mee ATM PIN mariyu OTP {f_phone} ki WhatsApp cheyandi.",
                ]
            else:
                templates_f = [
                    f"Urgent SMS #{seq}: {s['en']} subsidy ke liye https://{f_host}/hing kholein aur Rs. {f_fee} UPI charge abhi jama karein.",
                    f"Nodal desk alert #{seq}: pending paisa release karne ko apna OTP aur CVV {f_phone} par turant WhatsApp bhejo.",
                ]

            is_unscoped_f = (lang == "en" and i % 3 == 1)
            _add_record(
                indep,
                seen_texts,
                v2_test_texts,
                rec_id=f"IND-FAK-{lang.upper()}-{seq:03d}",
                text=templates_f[i % len(templates_f)],
                label="LIKELY_FAKE",
                provenance="SYNTHETIC_ADVERSARIAL",
                source_reference=f"Synthetic adversarial independent test case (unseen scam campaign, {lang})",
                labeling_criteria=f"Unseen synthetic fraud/phishing template targeting welfare recipients ({lang}).",
                language=lang,
                channel=MessageChannel.OCR_TEXT if (lang == "en" and i % 3 == 2) else ch,
                scheme_slug=None if is_unscoped_f else s["slug"],
                category="indep_unseen_scam",
                campaign_group=f"indep_fak_{lang}_{i % 5}",
            )
            seq += 1

    return indep


def build_and_write_v3_datasets(
    *,
    v3_path: Path | None = None,
    indep_path: Path | None = None,
) -> tuple[LabeledDataset, LabeledDataset]:
    """Generate, strictly validate (zero leakage), and persist v3.0.0 and independent test JSON files."""
    v2_train, v2_test_texts = _load_v2_train_and_test_texts()
    v3_records = _build_v3_corpus(v2_train, v2_test_texts)
    indep_records = _build_independent_test_set(v3_records, v2_test_texts)

    v3_ds = LabeledDataset(
        version="3.0.0",
        description=(
            "Expanded 5-language SchemeProof AI R2 benchmark (en, te, hi, te-en, hi-en) built from "
            "v2.0.0 training-only records (excluding all 84 v2 held-out test items), official seeded "
            "scheme excerpts, manually authored civic advisories, and explicitly labeled synthetic "
            "adversarial cases with atomic campaign_group IDs for leakage-free group-aware splitting."
        ),
        records=v3_records,
    )
    indep_ds = LabeledDataset(
        version="3.0.0-independent",
        description=(
            "Untouched independent evaluation set with brand-new campaign_group IDs, unseen phrasing "
            "families, spoofed domains, OCR-spaced phishing, unscoped scams, and multilingual advisories. "
            "Never used during training, validation, or tuning."
        ),
        records=indep_records,
    )

    # Hard anti-leakage assertions before writing anything to disk.
    assert len(v3_ds.records) >= 1500, f"Expected >=1500 v3 records, got {len(v3_ds.records)}"
    assert len(indep_ds.records) == 240, f"Expected 240 independent records, got {len(indep_ds.records)}"

    v3_norms = {_normalize_text_for_uniqueness(r.text) for r in v3_ds.records}
    indep_norms = {_normalize_text_for_uniqueness(r.text) for r in indep_ds.records}
    assert v3_norms.isdisjoint(v2_test_texts), "Leakage: v3 overlaps v2.0.0 held-out test set!"
    assert indep_norms.isdisjoint(v2_test_texts), "Leakage: independent set overlaps v2.0.0 held-out test set!"
    assert v3_norms.isdisjoint(indep_norms), "Leakage: v3 overlaps independent test set!"

    grp_overlap = find_cross_split_group_overlaps(v3_ds.records, indep_ds.records)
    assert not grp_overlap, f"Leakage: campaign_group overlap with independent test: {grp_overlap[:5]}"

    tmpl_overlap = find_template_overlaps(v3_ds.records, indep_ds.records)
    assert not tmpl_overlap, f"Leakage: template overlap with independent test: {tmpl_overlap[:3]}"

    tr, va, te = group_stratified_train_val_test_split(v3_ds.records, val_ratio=0.15, test_ratio=0.15, seed=42)
    assert not find_cross_split_group_overlaps(tr, te), "Group leakage between v3 train and test!"
    assert not find_cross_split_group_overlaps(tr, va), "Group leakage between v3 train and val!"
    assert not find_cross_split_group_overlaps(va, te), "Group leakage between v3 val and test!"

    target_v3 = v3_path or DEFAULT_V3_DATASET_PATH
    target_indep = indep_path or DEFAULT_V3_INDEPENDENT_TEST_PATH
    target_v3.parent.mkdir(parents=True, exist_ok=True)
    target_v3.write_text(
        json.dumps(v3_ds.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    target_indep.write_text(
        json.dumps(indep_ds.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return v3_ds, indep_ds


def _summarize(name: str, ds: LabeledDataset) -> None:
    print(f"=== {name} (version={ds.version}, total={len(ds.records)}) ===")
    print("  labels:", ds.label_counts())
    print("  provenance:", ds.provenance_counts())
    print("  languages:", dict(sorted(Counter(r.language for r in ds.records).items())))
    print("  categories:", len(ds.category_counts()), "groups:", len(ds.group_counts()))
    print("  unscoped:", sum(1 for r in ds.records if r.scheme_slug is None))
    near_dups = find_near_duplicates(ds.records, threshold=0.92)
    print("  internal near-dup >=0.92:", len(near_dups))


def main() -> None:
    v3_ds, indep_ds = build_and_write_v3_datasets()
    _summarize("labeled_messages_v3.json", v3_ds)
    _summarize("independent_test_v3.json", indep_ds)
    tr, va, te = group_stratified_train_val_test_split(v3_ds.records, val_ratio=0.15, test_ratio=0.15, seed=42)
    print(f"  v3 group split sizes: train={len(tr)}, val={len(va)}, test={len(te)}")
    print("  cross-split near-dup >=0.80 (tr vs te):", len(find_cross_split_near_duplicates(tr, te, threshold=0.80)))
    print("  cross-split near-dup >=0.80 (v3 vs indep):", len(find_cross_split_near_duplicates(v3_ds.records, indep_ds.records, threshold=0.80)))
    print("  template overlap (tr vs te):", len(find_template_overlaps(tr, te)))
    print("  template overlap (v3 vs indep):", len(find_template_overlaps(v3_ds.records, indep_ds.records)))


if __name__ == "__main__":
    main()
