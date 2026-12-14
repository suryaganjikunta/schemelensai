from datetime import date

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    Base,
    EligibilityRule,
    GovernmentLevel,
    RequiredDocument,
    ReviewStatus,
    RuleOperator,
    Scheme,
    SchemeCategory,
    SchemeSource,
    VerificationStatus,
)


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


def _create_category(session: Session, slug: str = "agriculture") -> SchemeCategory:
    cat = SchemeCategory(
        slug=slug,
        name={"en": "Agriculture", "te": "వ్యవసాయం"},
        description={"en": "Farming support", "te": None},
    )
    session.add(cat)
    session.flush()
    return cat


def test_central_and_state_scheme_relationships(db_session: Session):
    cat = _create_category(db_session)

    central = Scheme(
        slug="sample-central",
        category_id=cat.id,
        government_level=GovernmentLevel.CENTRAL,
        state_code=None,
        department={"en": "Ministry of Agriculture", "te": None},
        name={"en": "Sample Central", "te": "నమూనా కేంద్ర పథకం"},
        short_description={"en": "Central scheme", "te": None},
        verification_status=VerificationStatus.VERIFIED,
    )
    state = Scheme(
        slug="sample-state",
        category_id=cat.id,
        government_level=GovernmentLevel.STATE,
        state_code="AP",
        department={"en": "AP Social Welfare", "te": None},
        name={"en": "Sample State", "te": None},
        short_description={"en": "State scheme", "te": None},
        verification_status=VerificationStatus.PARTIALLY_VERIFIED,
    )
    db_session.add_all([central, state])
    db_session.flush()

    source = SchemeSource(
        scheme_id=central.id,
        source_key="official-portal",
        title="Official Portal",
        url="https://pmkisan.gov.in/",
        authority="Government of India",
        document_type="PORTAL",
        accessed_at=date(2026, 12, 14),
    )
    db_session.add(source)
    db_session.flush()

    rule = EligibilityRule(
        scheme_id=central.id,
        source_id=source.id,
        rule_key="must-be-farmer",
        field_name="occupation",
        operator=RuleOperator.EQ,
        rule_value={"value": "farmer"},
        description={"en": "Must be a farmer", "te": None},
        review_status=ReviewStatus.VERIFIED,
    )
    doc = RequiredDocument(
        scheme_id=central.id,
        source_id=source.id,
        document_key="aadhaar",
        name={"en": "Aadhaar Card", "te": "ఆధార్ కార్డు"},
        review_status=ReviewStatus.VERIFIED,
    )
    db_session.add_all([rule, doc])
    db_session.commit()

    loaded = db_session.scalar(select(Scheme).where(Scheme.slug == "sample-central"))
    assert loaded is not None
    assert loaded.category.slug == "agriculture"
    assert loaded.name["te"] == "నమూనా కేంద్ర పథకం"
    assert len(loaded.sources) == 1
    assert len(loaded.eligibility_rules) == 1
    assert loaded.eligibility_rules[0].source.url == "https://pmkisan.gov.in/"
    assert len(loaded.required_documents) == 1


def test_central_scheme_cannot_have_state_code(db_session: Session):
    cat = _create_category(db_session)
    invalid = Scheme(
        slug="bad-central",
        category_id=cat.id,
        government_level=GovernmentLevel.CENTRAL,
        state_code="AP",
        department={"en": "Ministry", "te": None},
        name={"en": "Bad Central", "te": None},
        short_description={"en": "Invalid", "te": None},
    )
    db_session.add(invalid)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_state_scheme_requires_state_code(db_session: Session):
    cat = _create_category(db_session)
    invalid = Scheme(
        slug="bad-state",
        category_id=cat.id,
        government_level=GovernmentLevel.STATE,
        state_code=None,
        department={"en": "State Dept", "te": None},
        name={"en": "Bad State", "te": None},
        short_description={"en": "Invalid", "te": None},
    )
    db_session.add(invalid)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_eligibility_rule_requires_source_id(db_session: Session):
    cat = _create_category(db_session)
    scheme = Scheme(
        slug="unsourced-rule-test",
        category_id=cat.id,
        government_level=GovernmentLevel.CENTRAL,
        state_code=None,
        department={"en": "Ministry", "te": None},
        name={"en": "Test", "te": None},
        short_description={"en": "Test", "te": None},
    )
    db_session.add(scheme)
    db_session.flush()

    rule = EligibilityRule(
        scheme_id=scheme.id,
        source_id=None,  # type: ignore[arg-type]
        rule_key="no-source",
        field_name="income",
        operator=RuleOperator.LTE,
        rule_value={"amount_inr": 100000},
        description={"en": "Unsourced rule", "te": None},
    )
    db_session.add(rule)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_all_verification_statuses_supported():
    assert {s.value for s in VerificationStatus} == {
        "VERIFIED",
        "PARTIALLY_VERIFIED",
        "UNVERIFIED",
        "OUTDATED",
    }
