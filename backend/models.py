import uuid
from sqlalchemy import Column, String, Numeric, Date, JSON, TIMESTAMP, Integer, ForeignKey, UniqueConstraint, create_engine
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship, sessionmaker, declarative_base
from backend.constants import PGHOST,PGPORT,PGUSER,PGDATABASE

def _build_database_url() -> str:
	url = f"postgresql+psycopg2://@{PGHOST}:{PGPORT}/{PGDATABASE}"
	return url

engine = create_engine(_build_database_url(), future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class Product(Base):
    __tablename__ = "product"
    product_id = Column(Integer, primary_key=True)
    category = Column(String, nullable=True)
    model = Column(String, nullable=True)
    storage = Column(String, nullable=True)
    color = Column(String, nullable=True)
    feature = Column(String, nullable=True)
    short_desc = Column(String, nullable=True)
    long_desc = Column(String, nullable=True)


class Country(Base):
    __tablename__ = "country"
    code = Column(String(2), primary_key=True)
    name = Column(String, nullable=False)


class Partner(Base):
    __tablename__ = "partner"
    partner_id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False, unique=True)


class PricingRecord(Base):
    __tablename__ = "pricing_records"
    record_id = Column(UUID, primary_key=True, default=uuid.uuid4)
    partner_id = Column(Integer, ForeignKey("partner.partner_id"), nullable=False, index=True)
    country = Column(String, nullable=False, index=True)
    raw_product_name = Column(String, nullable=True)
    product_id = Column(Integer, ForeignKey("product.product_id"), nullable=True, index=True)
    harmonised_product_name = Column(String, nullable=True)
    payment_freq = Column(String, nullable=False)  # monthly, once, weekly
    tenure = Column(Integer, nullable=True)
    price = Column(Numeric, nullable=True)
    valid_from = Column(TIMESTAMP, nullable=False, index=True)
    valid_to = Column(TIMESTAMP, nullable=True, index=True)
    partner = relationship("Partner")
    product = relationship("Product")
    __table_args__ = ()
    

class Rule(Base):
    __tablename__ = "rule"
    rule_id = Column(Integer, primary_key=True, autoincrement=True)
    target_field = Column(String, nullable=False)
    name = Column(String, nullable=False, unique=True)
    description = Column(String, nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.now())
    updated_at = Column(TIMESTAMP, server_default=func.now())


class DQOutput(Base):
    __tablename__ = "dq_output"
    # Composite primary key on (dq_id, rule_id)
    dq_id = Column(UUID, primary_key=True, default=uuid.uuid4)
    rule_id = Column(Integer, ForeignKey("rule.rule_id"), primary_key=True, index=True)
    status = Column(String, nullable=False)  # PASS/FAIL
    num_affected_records = Column(Integer, nullable=False)
    total_records = Column(Integer, nullable=False)
    checked_at = Column(TIMESTAMP, server_default=func.now())


class BadRecord(Base):
    __tablename__ = "bad_records"
    bad_id = Column(UUID, primary_key=True, default=uuid.uuid4)
    record_id = Column(UUID, ForeignKey("pricing_records.record_id"), nullable=False, index=True)
    dq_id = Column(UUID, nullable=False, index=True)
    failed_rule_ids = Column(ARRAY(Integer), nullable=False)
    detected_at = Column(TIMESTAMP, server_default=func.now())
