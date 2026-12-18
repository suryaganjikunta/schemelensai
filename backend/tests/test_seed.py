import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.seed import load_seed_payloads, seed_database
from app.models import (
    Base,
    EligibilityRule,
    GovernmentLevel,
    RequiredDocument,
    ReviewStatus,
    Scheme,
    SchemeCategory,
    SchemeSource,
    VerificationStatus,
)
from app.schemas.seed import SchemeSeed


@pytest.fixture
def db_session():
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_conn, _record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        yield session
    engine.dispose()


def test_seed_payloads_validate_strictly():
    categories, schemes = load_seed_payloads()
    assert len(categories) == 8
    assert len(schemes) == 21
    slugs = {s.slug for s in schemes}
    assert {"pm-kisan", "ap-post-matric-scholarship-rtf-mtf"}.issubset(slugs)
    assert sum(s.government_level == GovernmentLevel.CENTRAL for s in schemes) == 13
    assert sum(s.government_level == GovernmentLevel.STATE and s.state_code == "AP" for s in schemes) == 8

    by_slug = {s.slug: s for s in schemes}
    pm_kisan = by_slug["pm-kisan"]
    assert pm_kisan.government_level == GovernmentLevel.CENTRAL
    assert pm_kisan.state_code is None
    assert pm_kisan.verification_status == VerificationStatus.VERIFIED
    assert all(s.url.startswith("https://") for s in pm_kisan.sources)

    ap_pms = by_slug["ap-post-matric-scholarship-rtf-mtf"]
    assert ap_pms.government_level == GovernmentLevel.STATE
    assert ap_pms.state_code == "AP"
    assert ap_pms.verification_status == VerificationStatus.PARTIALLY_VERIFIED
    assert any(r.review_status == ReviewStatus.NEEDS_REVIEW for r in ap_pms.eligibility_rules)

    assert all(s.url.startswith("https://") for scheme in schemes for s in scheme.sources)


def test_seed_is_idempotent_across_repeated_runs(db_session: Session):
    first = seed_database(db_session)
    second = seed_database(db_session)

    assert first == second
    assert db_session.scalar(select(func.count()).select_from(SchemeCategory)) == first.categories
    assert db_session.scalar(select(func.count()).select_from(Scheme)) == first.schemes
    assert db_session.scalar(select(func.count()).select_from(SchemeSource)) == first.sources
    assert db_session.scalar(select(func.count()).select_from(EligibilityRule)) == first.eligibility_rules
    assert db_session.scalar(select(func.count()).select_from(RequiredDocument)) == first.required_documents

    # Every eligibility rule and required document must link to a source belonging to the same scheme.
    rules = db_session.scalars(select(EligibilityRule)).all()
    assert len(rules) == first.eligibility_rules
    for rule in rules:
        assert rule.source_id is not None
        assert rule.source.scheme_id == rule.scheme_id

    docs = db_session.scalars(select(RequiredDocument)).all()
    assert len(docs) == first.required_documents
    for doc in docs:
        assert doc.source_id is not None
        assert doc.source.scheme_id == doc.scheme_id


def test_seed_schema_rejects_rule_with_unknown_source():
    with pytest.raises(ValidationError, match="unknown source_key"):
        SchemeSeed.model_validate(
            {
                "slug": "bad-scheme",
                "category_slug": "agriculture",
                "government_level": "CENTRAL",
                "state_code": None,
                "department": {"en": "Ministry"},
                "name": {"en": "Bad Scheme"},
                "short_description": {"en": "Test"},
                "sources": [
                    {
                        "source_key": "src-1",
                        "title": "Portal",
                        "url": "https://example.gov.in/",
                        "authority": "GoI",
                        "document_type": "PORTAL",
                        "accessed_at": "2026-12-14",
                    }
                ],
                "eligibility_rules": [
                    {
                        "rule_key": "r1",
                        "source_key": "missing-src",
                        "field_name": "age",
                        "operator": "GTE",
                        "rule_value": {"years": 18},
                        "description": {"en": "Age >= 18"},
                    }
                ],
            }
        )
