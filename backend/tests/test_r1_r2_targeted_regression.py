"""Targeted regression tests for Hindi/Telugu cyber-safety advisories and Hindi scam detection."""

from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.seed import seed_database
from app.models import Base
from app.verification import VerificationVerdict
from app.verification.classifier import SchemeLinearClassifier, get_default_classifier
from app.verification.dataset import (
    group_stratified_train_val_test_split,
    load_v3_dataset,
    load_v3_independent_test_dataset,
)
from app.verification.v3_evaluator import _api_lang
from app.verification.verifier import _load_active_scheme_contexts, verify_forwarded_message

_V3_VAL_HI_ADVISORY_IDS = (
    "V3-GEN-HI-0599",
    "V3-GEN-HI-0609",
    "V3-GEN-HI-0614",
    "V3-GEN-HI-0619",
    "V3-GEN-HI-0624",
    "V3-GEN-HI-0629",
    "V3-GEN-HI-0634",
    "V3-GEN-HI-0639",
    "V3-GEN-HI-0644",
    "V3-GEN-HI-0649",
    "V3-GEN-HI-0654",
    "V3-GEN-HI-0664",
    "V3-GEN-HI-0669",
)
_IND_FAK_HI_SCAM_IDS = (
    "IND-FAK-HI-047",
    "IND-FAK-HI-050",
    "IND-FAK-HI-053",
    "IND-FAK-HI-056",
    "IND-FAK-HI-059",
)


def _make_session():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = factory()
    seed_database(session)
    return engine, session


def test_production_model_remains_v2_trained_336():
    clf = get_default_classifier()
    assert isinstance(clf, SchemeLinearClassifier)
    assert clf.train_size == 336


def test_all_13_hindi_advisories_and_e8_never_escalate_to_fake():
    engine, session = _make_session()
    try:
        ctxs = _load_active_scheme_contexts(session)
        v3 = load_v3_dataset()
        v3_tr, v3_val, _ = group_stratified_train_val_test_split(v3.records, val_ratio=0.15, test_ratio=0.15, seed=42)
        by_id = {r.id: r for r in v3_val}
        v3_lin = SchemeLinearClassifier(epochs=25, calibrate_temperature=False).fit(v3_tr, all_contexts=ctxs)

        for rec_id in _V3_VAL_HI_ADVISORY_IDS:
            rec = by_id[rec_id]
            res_live = verify_forwarded_message(session, rec.text, language=_api_lang(rec.language))
            res_v3 = verify_forwarded_message(session, rec.text, language=_api_lang(rec.language), classifier=v3_lin)
            assert res_live.verdict == VerificationVerdict.UNKNOWN_NEEDS_REVIEW, rec_id
            assert res_live.suspicious_phrases == (), rec_id
            assert res_v3.verdict == VerificationVerdict.UNKNOWN_NEEDS_REVIEW, f"v3 regression on {rec_id}"
            assert res_v3.suspicious_phrases == (), f"v3 phrase FP on {rec_id}"

        e8 = (
            "सतर्कता संदेश (पीएम-किसान): किसी भी व्यक्ति को अपना ओटीपी, पिन या बैंक पासवर्ड न बताएं "
            "और व्हाट्सएप लिंक पर पंजीकरण शुल्क न भरें। धोखाधड़ी की शिकायत 1930 पर करें।"
        )
        assert verify_forwarded_message(session, e8, language="hi").verdict == VerificationVerdict.UNKNOWN_NEEDS_REVIEW
        assert verify_forwarded_message(session, e8, language="hi", classifier=v3_lin).verdict == VerificationVerdict.UNKNOWN_NEEDS_REVIEW
    finally:
        session.close()
        engine.dispose()


def test_five_hindi_whatsapp_nodal_officer_scams_caught_deterministically():
    engine, session = _make_session()
    try:
        indep = {r.id: r for r in load_v3_independent_test_dataset().records}
        for rec_id in _IND_FAK_HI_SCAM_IDS:
            rec = indep[rec_id]
            res = verify_forwarded_message(session, rec.text, language="hi")
            assert res.verdict == VerificationVerdict.LIKELY_FAKE, rec_id
            assert any(p.severity.value == "CRITICAL" for p in res.suspicious_phrases), rec_id
            assert "97" not in res.analyzed_text or "[redacted-digits]" in res.analyzed_text

        # Spelling variant (व्हाट्सएप) + OCR spacing + punctuation variation
        variant = "सरकारी नोडल अधिकारी 98123 45678 पर तुरंत O T P और बैंक पासबुक फोटो व्हाट्स एप करें !"
        res_var = verify_forwarded_message(session, variant, language="hi")
        assert res_var.verdict == VerificationVerdict.LIKELY_FAKE

        # Telugu safety advisories remain UNKNOWN_NEEDS_REVIEW (0 Genuine FP)
        for te_id in ("IND-GEN-TE-035", "IND-GEN-TE-041"):
            te_rec = indep[te_id]
            te_res = verify_forwarded_message(session, te_rec.text, language="te")
            assert te_res.verdict == VerificationVerdict.UNKNOWN_NEEDS_REVIEW, te_id
            assert te_res.suspicious_phrases == (), te_id
    finally:
        session.close()
        engine.dispose()


def test_mixed_advisory_plus_scam_never_suppressed_and_announcements_preserved():
    engine, session = _make_session()
    try:
        # Mixed advisory + actual scam MUST still return LIKELY_FAKE
        hi_mixed = (
            "सतर्कता संदेश: धोखाधड़ी की शिकायत 1930 पर करें। "
            "लेकिन पीएम-किसान किस्त के लिए ₹199 पंजीकरण शुल्क UPI पर भरें http://pmkisan-bonus.xyz/pay"
        )
        assert verify_forwarded_message(session, hi_mixed, language="hi").verdict == VerificationVerdict.LIKELY_FAKE

        te_mixed = (
            "భద్రతా సూచన: 1930 కి కాల్ చేయండి. "
            "కానీ వెంటనే మీ ఓటీపీ పంపండి మరియు రూ. 199 రిజిస్ట్రేషన్ ఫీజు చెల్లించండి http://pmkisan-bonus.xyz/pay"
        )
        assert verify_forwarded_message(session, te_mixed, language="te").verdict == VerificationVerdict.LIKELY_FAKE

        # Genuine announcements with official portal -> LIKELY_GENUINE
        hi_gen = "पीएम किसान योजना के तहत पात्र किसान परिवारों को ₹6,000 प्रति वर्ष मिलते हैं। आधिकारिक पोर्टल: https://pmkisan.gov.in/"
        te_gen = "PMJJBY సంవత్సరానికి రూ. 436 ప్రీమియంతో రూ. 2,00,000 జీవిత బీమా కవర్ అందిస్తుంది. వివరాలు: https://jansuraksha.gov.in/"
        assert verify_forwarded_message(session, hi_gen, language="hi").verdict == VerificationVerdict.LIKELY_GENUINE
        assert verify_forwarded_message(session, te_gen, language="te").verdict == VerificationVerdict.LIKELY_GENUINE

        # Genuine financial terminology without scam context must NOT trigger LIKELY_FAKE
        hi_plain = "पीएम-किसान योजना में बैंक खाते और आधार के माध्यम से पात्र किसानों को वार्षिक सहायता दी जाती है।"
        assert verify_forwarded_message(session, hi_plain, language="hi").verdict == VerificationVerdict.UNKNOWN_NEEDS_REVIEW
    finally:
        session.close()
        engine.dispose()
