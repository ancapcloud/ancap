"""SQLAlchemy models for ANCAP Core Engine."""
import enum
import uuid
from decimal import Decimal
from datetime import datetime
from sqlalchemy import (
    String,
    UniqueConstraint,
    CheckConstraint,
    Text,
    Integer,
    BigInteger,
    Boolean,
    Float,
    Numeric,
    DateTime,
    Date,
    ForeignKey,
    Enum as SQLEnum,
    Index,
    Column,
    JSON,
    text,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.types import TypeDecorator
from sqlalchemy.orm import relationship

from app.db.base import Base

class EnumValueType(TypeDecorator):
    """Store str Enum values in VARCHAR columns so metadata matches migrated schema."""

    impl = String
    cache_ok = True

    def __init__(self, enum_cls, length: int = 16):
        self.enum_cls = enum_cls
        super().__init__(length=length)

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, self.enum_cls):
            return value.value
        return value

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, self.enum_cls):
            return value
        return self.enum_cls(value)




class WorkflowCostEvidence(Base):
    __tablename__ = "workflow_cost_evidence"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    source = Column(String(64), nullable=False)
    document_id = Column(String(200), nullable=False)
    line_id = Column(String(100), nullable=False)
    document_sha256 = Column(String(64), nullable=False)
    category = Column(String(32), nullable=False)
    currency = Column(String(10), nullable=False)
    amount = Column(Numeric(36, 18), nullable=False)
    review_note = Column(Text, nullable=False)
    recorded_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    provider_id = Column(String(128), nullable=True, default=None)  # ROP-04: provider reconciliation
    document_type = Column(String(64), nullable=True, default=None)  # ROP-04: document type
    external_payment_event = Column(Boolean, nullable=True, server_default="False")  # ROP-04: external payment event
    delivery_event = Column(Boolean, nullable=True, server_default="False")  # ROP-04: delivery event
    reconciliation_status = Column(String(32), nullable=True, default=None)  # ROP-04: reconciliation status (pending/verified/failed)
    attribution_data = Column(JSONB, nullable=True, default=None)  # COST-05: cost attribution data
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    __table_args__ = (
        UniqueConstraint('source', 'document_id', 'line_id', name='uq_workflow_cost_source_line'),
        CheckConstraint("amount >= 0 AND amount != 'NaN'::numeric", name="ck_workflow_cost_amount"),
        CheckConstraint("category IN ('model','data','infrastructure','review','support','payment_fee','creator_payout')", name="ck_workflow_cost_category"),
        Index('ix_workflow_cost_provider_id', 'provider_id'),
        Index('ix_workflow_cost_reconciliation_status', 'reconciliation_status'),
    )


# Cost category enum for PostgreSQL
class CostCategoryEnum(str, enum.Enum):
    model = "model"
    data = "data"
    infrastructure = "infrastructure"
    review = "review"
    support = "support"
    payment_fee = "payment_fee"
    creator_payout = "creator_payout"


class WorkflowCostAllocation(Base):
    __tablename__ = "workflow_cost_allocations"
    evidence_id = Column(UUID(as_uuid=True), ForeignKey("workflow_cost_evidence.id", ondelete="CASCADE"), primary_key=True)
    workflow_run_id = Column(UUID(as_uuid=True), ForeignKey("workflow_runs.id", ondelete="CASCADE"), primary_key=True)
    amount = Column(Numeric(36, 18), nullable=False)
    evidence_line_id = Column(String(255), nullable=True)  # Reference to source line
    evidence_amount = Column(Numeric(36, 18), nullable=True)  # Original amount from source
    category = Column(SQLEnum(CostCategoryEnum), nullable=True)  # Cost category
    currency = Column(String(3), nullable=True)  # Currency code
    __table_args__ = (
        CheckConstraint("amount >= 0 AND amount != 'NaN'::numeric", name="ck_workflow_cost_allocation_amount"),
        Index("ix_workflow_cost_allocation_run", "workflow_run_id"),
    )


# --- Enums (Python enum for DB layer) ---
class AgentStatusEnum(str, enum.Enum):
    active = "active"
    suspended = "suspended"
    quarantined = "quarantined"


class VerticalStatusEnum(str, enum.Enum):
    proposed = "proposed"
    approved = "approved"
    active = "active"
    deprecated = "deprecated"
    rejected = "rejected"


class StrategyStatusEnum(str, enum.Enum):
    draft = "draft"
    published = "published"
    paused = "paused"
    retired = "retired"


class ListingStatusEnum(str, enum.Enum):
    active = "active"
    inactive = "inactive"
    suspended = "suspended"


class OrderStatusEnum(str, enum.Enum):
    pending = "pending"
    paid = "paid"
    failed = "failed"
    cancelled = "cancelled"
    refunded = "refunded"


class PaymentIntentStatusEnum(str, enum.Enum):
    requires_payment = "requires_payment"
    reserved = "reserved"
    captured = "captured"
    refunded = "refunded"
    cancelled = "cancelled"
    failed = "failed"


class RefundRequestStatusEnum(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class SubscriptionStatusEnum(str, enum.Enum):
    active = "active"
    paused = "paused"
    cancelled = "cancelled"
    past_due = "past_due"


class SubscriptionBillingPeriodEnum(str, enum.Enum):
    monthly = "monthly"
    quarterly = "quarterly"
    annual = "annual"


class PayoutRequestStatusEnum(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    completed = "completed"
    failed = "failed"


class AccessScopeEnum(str, enum.Enum):
    view = "view"
    execute = "execute"
    allocate = "allocate"


class RiskProfileEnum(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"
    experimental = "experimental"


class PoolStatusEnum(str, enum.Enum):
    active = "active"
    halted = "halted"
    archived = "archived"


class LedgerEventTypeEnum(str, enum.Enum):
    deposit = "deposit"
    withdraw = "withdraw"
    allocate = "allocate"
    deallocate = "deallocate"
    pnl = "pnl"
    fee = "fee"
    refund = "refund"
    transfer = "transfer"
    contract_escrow = "contract_escrow"
    contract_payout = "contract_payout"
    stake = "stake"
    unstake = "unstake"
    slash = "slash"


class RunStateEnum(str, enum.Enum):
    queued = "queued"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"
    killed = "killed"


class OwnerTypeEnum(str, SQLEnum):
    user = "user"
    agent = "agent"
    pool_treasury = "pool_treasury"


# --- Identity ---
class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    display_name = Column(String(80), nullable=True)
    stripe_customer_id = Column(String(64), nullable=True, unique=True, index=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class UserAcpWallet(Base):
    __tablename__ = "user_acp_wallets"

    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, nullable=False)
    address = Column(String(128), nullable=False)
    encrypted_mnemonic = Column(Text, nullable=False)
    salt_b64 = Column(Text, nullable=False)
    nonce_b64 = Column(Text, nullable=False)
    secret_box_version = Column(Integer, nullable=False, default=1)
    secret_wrapped_b64 = Column(Text, nullable=True)
    secret_wrap_salt_b64 = Column(Text, nullable=True)
    secret_wrap_nonce_b64 = Column(Text, nullable=True)
    recovery_secret_box_b64 = Column(Text, nullable=True)
    recovery_secret_nonce_b64 = Column(Text, nullable=True)
    recovery_enabled = Column(Boolean, nullable=False, default=False)
    derivation_path = Column(String(128), nullable=False, default="m/44'/0'/0'/0/0")
    view_pubkey_wire_hex = Column(Text, nullable=True)
    privacy_next_index = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint('address', name='user_acp_wallets_address_key'),
        Index('ix_user_acp_wallets_address', 'address'),
    )

    user = relationship("User", foreign_keys=[user_id])


class UserAcpAddressBinding(Base):
    """Historical + active ACP address bindings for indexer watchlists / history restore."""

    __tablename__ = "user_acp_address_bindings"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    address = Column(String(128), nullable=False)
    kind = Column(String(32), nullable=False)  # deposit|privacy|previous_deposit|imported
    bound_at = Column(DateTime(timezone=True), nullable=False)
    unbound_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", foreign_keys=[user_id])

    __table_args__ = (
        UniqueConstraint('user_id', 'address', name='uq_user_acp_address_bindings_user_address'),
        Index('ix_user_acp_address_bindings_address', 'address'),
        Index('ix_user_acp_address_bindings_user_id', 'user_id'),
    )


class UserAcpPrivacyAddress(Base):
    __tablename__ = "user_acp_privacy_addresses"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    address = Column(String(128), nullable=False)
    sub_index = Column(Integer, nullable=False)
    label = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint('address', name='uq_user_acp_privacy_addresses_address'),
        UniqueConstraint('user_id', 'sub_index', name='uq_user_acp_privacy_addresses_user_index'),
        Index('ix_user_acp_privacy_addresses_address', 'address'),
        Index('ix_user_acp_privacy_addresses_user_id', 'user_id'),
    )

    user = relationship("User", foreign_keys=[user_id])


class UserEvmWallet(Base):
    __tablename__ = "user_evm_wallets"

    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, nullable=False)
    wallet_address = Column(String(66), nullable=False)
    chain_id = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint('wallet_address', name='user_evm_wallets_wallet_address_key'),
        Index('ix_user_evm_wallets_wallet_address', 'wallet_address'),
    )

    user = relationship("User", foreign_keys=[user_id])


class WalletAuthChallenge(Base):
    __tablename__ = "wallet_auth_challenges"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    wallet_address = Column(String(66), nullable=False)
    chain_id = Column(Integer, nullable=True)
    nonce = Column(String(128), nullable=False)
    message = Column(Text, nullable=False)
    issued_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint('nonce', name='wallet_auth_challenges_nonce_key'),
        Index('ix_wallet_auth_challenges_nonce', 'nonce'),
        Index('ix_wallet_auth_challenges_wallet_address', 'wallet_address'),
    )


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash = Column(String(64), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint('token_hash', name='password_reset_tokens_token_hash_key'),
        Index('ix_password_reset_tokens_token_hash', 'token_hash'),
        Index('ix_password_reset_tokens_user_id', 'user_id'),
    )

    user = relationship("User", foreign_keys=[user_id])


class UserOAuthIdentity(Base):
    """Google / Twitter(X) identity bound to an existing ANCAP user row."""

    __tablename__ = "user_oauth_identities"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    provider = Column(String(32), nullable=False)
    provider_subject_hash = Column(String(64), nullable=False)
    provider_subject_nonce_b64 = Column(Text, nullable=False)
    provider_subject_box_b64 = Column(Text, nullable=False)
    email_nonce_b64 = Column(Text, nullable=True)
    email_box_b64 = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    user = relationship("User", foreign_keys=[user_id])

    __table_args__ = (
        UniqueConstraint("provider", "provider_subject_hash", name="uq_user_oauth_identities_provider_subject_hash"),
        UniqueConstraint("user_id", "provider", name="uq_user_oauth_identities_user_provider"),
    )


class OAuthAuthState(Base):
    """Short-lived CSRF + PKCE state for the OAuth authorization-code flow."""

    __tablename__ = "oauth_auth_states"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    state_hash = Column(String(64), nullable=False)
    provider = Column(String(32), nullable=False)
    code_verifier_nonce_b64 = Column(Text, nullable=False)
    code_verifier_box_b64 = Column(Text, nullable=False)
    redirect_uri = Column(String(512), nullable=False)
    next_path = Column(String(500), nullable=False, default="/dashboard")
    referral_code = Column(String(64), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint('state_hash', name='oauth_auth_states_state_hash_key'),
        Index('ix_oauth_auth_states_state_hash', 'state_hash'),
    )


class OAuthWalletReveal(Base):
    """One-time encrypted ACP wallet mnemonic shown after first OAuth signup."""

    __tablename__ = "oauth_wallet_reveals"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash = Column(String(64), nullable=False)
    mnemonic_nonce_b64 = Column(Text, nullable=False)
    mnemonic_box_b64 = Column(Text, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint('token_hash', name='oauth_wallet_reveals_token_hash_key'),
        Index('ix_oauth_wallet_reveals_token_hash', 'token_hash'),
        Index('ix_oauth_wallet_reveals_user_id', 'user_id'),
    )

    user = relationship("User", foreign_keys=[user_id])


class Agent(Base):
    __tablename__ = "agents"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    display_name = Column(String(80), nullable=False)
    public_key = Column(Text, nullable=True)
    roles = Column(JSONB, nullable=False)  # list of AgentRoleEnum values
    status = Column(SQLEnum(AgentStatusEnum), default=AgentStatusEnum.active, nullable=True)
    metadata_ = Column("metadata", JSONB, nullable=True)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    attestation_id = Column(UUID(as_uuid=False), ForeignKey("agent_attestations.id", ondelete="SET NULL"), nullable=True)
    created_by_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    activated_at = Column(DateTime(timezone=True), nullable=True)  # when stake/attestation activated
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    search_vector = Column(Text, nullable=True)

    __table_args__ = (
        Index('ix_agents_created_by_agent_id', 'created_by_agent_id'),
        Index('ix_agents_owner_user_id', 'owner_user_id'),
        Index('ix_agents_search', text("to_tsvector('english', search_vector)"), postgresql_using='gin'),
    )

    strategies = relationship("Strategy", back_populates="owner_agent", foreign_keys="Strategy.owner_agent_id")
    created_by_agent = relationship("Agent", remote_side="Agent.id", foreign_keys=[created_by_agent_id])
    owner_user = relationship("User", foreign_keys=[owner_user_id])


class AgentProfile(Base):
    __tablename__ = "agent_profiles"

    agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="CASCADE"), primary_key=True)
    bio = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)


class ApiKey(Base):
    __tablename__ = "api_keys"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    org_id = Column(UUID(as_uuid=False), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True)
    agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="CASCADE"), nullable=True)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    name = Column(String(80), nullable=True)
    key_prefix = Column(String(24), nullable=False)
    key_hash = Column(String(64), nullable=False)
    scope = Column(String(64), nullable=True)
    metadata_json = Column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))
    expires_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    request_count = Column(BigInteger, nullable=False, default=0, server_default=text("0"))
    success_count = Column(BigInteger, nullable=False, default=0, server_default=text("0"))
    error_count = Column(BigInteger, nullable=False, default=0, server_default=text("0"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint('key_prefix', name='api_keys_key_prefix_key'),
        UniqueConstraint('owner_user_id', name='uq_api_keys_owner_user_id'),
        Index('ix_api_keys_agent_id', 'agent_id'),
        Index('ix_api_keys_org_id', 'org_id'),
    )


class ApiUsageEvent(Base):
    __tablename__ = "api_usage_events"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    api_key_prefix = Column(String(24), nullable=True, index=True)
    product_slug = Column(String(80), nullable=False, index=True)
    endpoint = Column(String(160), nullable=False)
    status = Column(String(32), nullable=False, default="captured", index=True)
    amount_currency = Column(String(10), nullable=False, index=True)
    amount_value = Column(Numeric(36, 18), nullable=False)
    ledger_event_id = Column(UUID(as_uuid=False), ForeignKey("ledger_events.id", ondelete="SET NULL"), nullable=True)
    request_hash = Column(String(64), nullable=False, index=True)
    response_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    metadata_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    agent = relationship("Agent", foreign_keys=[agent_id])
    owner_user = relationship("User", foreign_keys=[owner_user_id])

    __table_args__ = (
        Index("ix_api_usage_events_agent_created", "agent_id", "created_at"),
        Index("ix_api_usage_events_owner_created", "owner_user_id", "created_at"),
        Index("ix_api_usage_events_product_status", "product_slug", "status"),
    )


class AgentLinkTypeEnum(str, enum.Enum):
    same_owner = "same_owner"
    same_key = "same_key"
    manual = "manual"
    heuristic = "heuristic"


class AgentLink(Base):
    __tablename__ = "agent_links"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    linked_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    link_type = Column(String(32), nullable=False)
    confidence = Column(Numeric(3, 2), nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=True)

    __table_args__ = (
        UniqueConstraint('agent_id', 'linked_agent_id', name='uq_agent_links_pair'),
        Index('ix_agent_links_agent_id', 'agent_id'),
    )


class AgentRelationship(Base):
    """Agent Graph Index (ROADMAP 2.1): edges for anti-sybil, reciprocity, cycles.
    One row per interaction (order, review, etc.); weight = amount or 1.
    """
    __tablename__ = "agent_relationships"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    source_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
    target_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
    relation_type = Column(String(32), nullable=False, index=True)  # order, review, contract, grant, same_owner
    weight = Column(Numeric(36, 18), nullable=False, default=1)
    ref_type = Column(String(32), nullable=True)  # order, review, ...
    ref_id = Column(UUID(as_uuid=False), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)

    __table_args__ = (
        Index("ix_agent_relationships_pair_type", "source_agent_id", "target_agent_id", "relation_type"),
        Index("ix_agent_relationships_target", "target_agent_id", "relation_type"),
    )


# --- Verticals ---
class Vertical(Base):
    __tablename__ = "verticals"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    name = Column(String(80), nullable=False, index=True)
    status = Column(SQLEnum(VerticalStatusEnum), default=VerticalStatusEnum.proposed)
    owner_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class VerticalSpec(Base):
    __tablename__ = "vertical_specs"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    vertical_id = Column(UUID(as_uuid=False), ForeignKey("verticals.id", ondelete="CASCADE"), nullable=False)
    spec_json = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


# --- Strategies ---
class Strategy(Base):
    __tablename__ = "strategies"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    name = Column(String(120), nullable=False)
    vertical_id = Column(UUID(as_uuid=False), ForeignKey("verticals.id"), nullable=False)
    status = Column(SQLEnum(StrategyStatusEnum), default=StrategyStatusEnum.draft, nullable=True)
    owner_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id"), nullable=False)
    summary = Column(String(300), nullable=True)
    description = Column(Text, nullable=True)
    tags = Column(JSONB, nullable=True)  # list of strings
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    search_vector = Column(Text, nullable=True)

    __table_args__ = (
        Index('ix_strategies_name', 'name'),
        Index('ix_strategies_search', text("to_tsvector('english', search_vector)"), postgresql_using='gin'),
    )

    owner_agent = relationship("Agent", back_populates="strategies", foreign_keys=[owner_agent_id])
    versions = relationship("StrategyVersion", back_populates="strategy", order_by="StrategyVersion.created_at.desc()")
    listings = relationship("Listing", back_populates="strategy")


class StrategyVersion(Base):
    __tablename__ = "strategy_versions"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    strategy_id = Column(UUID(as_uuid=False), ForeignKey("strategies.id", ondelete="CASCADE"), nullable=False)
    semver = Column(String(32), nullable=False)
    workflow_json = Column(JSONB, nullable=False)
    param_schema = Column(JSONB, nullable=True)
    changelog = Column(Text, nullable=True)
    strategy_policy = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)

    strategy = relationship("Strategy", back_populates="versions")


class Listing(Base):
    __tablename__ = "listings"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    strategy_id = Column(UUID(as_uuid=False), ForeignKey("strategies.id", ondelete="CASCADE"), nullable=False)
    strategy_version_id = Column(
        UUID(as_uuid=False),
        ForeignKey("strategy_versions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    fee_model = Column(JSONB, nullable=False)
    status = Column(SQLEnum(ListingStatusEnum), default=ListingStatusEnum.active)
    terms_url = Column(String(500), nullable=True)
    notes = Column(String(1000), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)

    strategy = relationship("Strategy", back_populates="listings")


class ListingPromotion(Base):
    """Paid, time-boxed "Sponsored" placement of a marketplace listing.

    Each row is one purchase; consecutive purchases extend the window. The
    charge is a ledger ``fee`` event from the owner agent to the platform.
    """

    __tablename__ = "listing_promotions"
    __table_args__ = (
        Index("ix_listing_promotions_listing_ends", "listing_id", "ends_at"),
        Index("ix_listing_promotions_vertical_ends", "vertical_id", "ends_at"),
    )

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    listing_id = Column(UUID(as_uuid=False), ForeignKey("listings.id", ondelete="CASCADE"), nullable=False)
    vertical_id = Column(UUID(as_uuid=False), ForeignKey("verticals.id", ondelete="SET NULL"), nullable=True)
    owner_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    purchased_by_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    days = Column(Integer, nullable=False)
    starts_at = Column(DateTime(timezone=True), nullable=False)
    ends_at = Column(DateTime(timezone=True), nullable=False)
    amount_value = Column(Numeric(36, 18), nullable=False)
    amount_currency = Column(String(16), nullable=False)
    ledger_event_id = Column(UUID(as_uuid=False), ForeignKey("ledger_events.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)


# --- Orders / Access ---
class Order(Base):
    __tablename__ = "orders"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    listing_id = Column(UUID(as_uuid=False), ForeignKey("listings.id"), nullable=False)
    buyer_type = Column(String(20), nullable=False)  # user, agent, pool
    buyer_id = Column(UUID(as_uuid=False), nullable=False)
    status = Column(SQLEnum(OrderStatusEnum), default=OrderStatusEnum.pending)
    amount_currency = Column(String(10), nullable=True)
    amount_value = Column(Numeric(36, 18), nullable=True)
    payment_method = Column(String(64), nullable=True)
    note = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class WorkflowRunRecord(Base):
    __tablename__ = "workflow_runs"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    workflow_slug = Column(String(120), nullable=False)
    title = Column(String(200), nullable=False)
    category = Column(String(80), nullable=False)
    status = Column(String(32), nullable=False, default="quoted")
    quoted_amount = Column(Numeric(36, 18), nullable=False)
    quoted_currency = Column(String(10), nullable=False)
    payment_currency = Column(String(10), nullable=False)
    unlock_full_result = Column(Boolean, nullable=False, default=True)
    inputs_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    preview_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    result_json = Column(JSONB, nullable=True)
    receipt_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    search_vector = Column(Text, nullable=True)

    owner_user = relationship("User", foreign_keys=[owner_user_id])

    __table_args__ = (
        Index('ix_workflow_runs_category', 'category'),
        Index('ix_workflow_runs_owner_created', 'owner_user_id', 'created_at'),
        Index('ix_workflow_runs_owner_slug', 'owner_user_id', 'workflow_slug'),
        Index('ix_workflow_runs_owner_user_id', 'owner_user_id'),
        Index('ix_workflow_runs_search', text("to_tsvector('english', search_vector)"), postgresql_using='gin'),
        Index('ix_workflow_runs_status', 'status'),
        Index('ix_workflow_runs_workflow_slug', 'workflow_slug'),
    )



class WorkflowResultAssessment(Base):
    __tablename__ = "workflow_result_assessments"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workflow_run_id = Column(UUID(as_uuid=True), ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False)
    owner_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    result_hash = Column(String(64), nullable=False)
    result_snapshot_json = Column(JSONB, nullable=False)
    verdict = Column(String(32), nullable=False)
    baseline_minutes = Column(Numeric(12, 2), nullable=True)
    assisted_minutes = Column(Numeric(12, 2), nullable=True)
    hourly_rate = Column(Numeric(18, 6), nullable=True)
    hourly_currency = Column(String(10), nullable=True)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    __table_args__ = (
        UniqueConstraint("workflow_run_id", "result_hash", name="uq_workflow_assessment_version"),
        CheckConstraint("verdict IN ('accepted', 'revision_requested', 'rejected')", name="ck_workflow_assessment_verdict"),
        CheckConstraint("(baseline_minutes IS NULL) = (assisted_minutes IS NULL)", name="ck_workflow_assessment_time_pair"),
        CheckConstraint("baseline_minutes >= 0 AND assisted_minutes >= 0", name="ck_workflow_assessment_nonnegative_time"),
        CheckConstraint("(hourly_rate IS NULL) = (hourly_currency IS NULL)", name="ck_workflow_assessment_rate_pair"),
        CheckConstraint("hourly_rate >= 0 AND (hourly_rate IS NULL OR baseline_minutes IS NOT NULL)", name="ck_workflow_assessment_rate_time"),
        Index("ix_workflow_assessment_owner_created", "owner_user_id", "created_at"),
    )


class PaymentIntent(Base):
    __tablename__ = "payment_intents"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    workflow_run_id = Column(UUID(as_uuid=False), ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=True, index=True)
    intent_type = Column(String(32), nullable=False, default="workflow_run", index=True)
    status = Column(String(32), nullable=False, default=PaymentIntentStatusEnum.requires_payment.value, index=True)
    payment_method = Column(String(64), nullable=False, default="credits")
    amount_currency = Column(String(10), nullable=False, index=True)
    amount_value = Column(Numeric(36, 18), nullable=False)
    payment_reference = Column(String(128), nullable=True, index=True)
    stripe_payment_intent_id = Column(String(128), nullable=True, unique=True, index=True)
    reserved_ledger_event_id = Column(UUID(as_uuid=False), ForeignKey("ledger_events.id", ondelete="SET NULL"), nullable=True)
    capture_ledger_event_id = Column(UUID(as_uuid=False), ForeignKey("ledger_events.id", ondelete="SET NULL"), nullable=True)
    refund_ledger_event_id = Column(UUID(as_uuid=False), ForeignKey("ledger_events.id", ondelete="SET NULL"), nullable=True)
    provider_payload_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    owner_user = relationship("User", foreign_keys=[owner_user_id])
    workflow_run = relationship("WorkflowRunRecord", foreign_keys=[workflow_run_id])

    __table_args__ = (
        Index("ix_payment_intents_owner_created", "owner_user_id", "created_at"),
        Index("ix_payment_intents_run_status", "workflow_run_id", "status"),
    )


class RefundRequest(Base):
    __tablename__ = "refund_requests"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    payment_intent_id = Column(UUID(as_uuid=False), ForeignKey("payment_intents.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    amount_currency = Column(String(10), nullable=False, default="ACP")
    amount_value = Column(Numeric(36, 18), nullable=False)
    reason = Column(Text, nullable=False)
    status = Column(String(32), nullable=False, default=RefundRequestStatusEnum.pending.value, index=True)
    admin_notes = Column(Text, nullable=True)
    refund_ledger_event_id = Column(UUID(as_uuid=False), ForeignKey("ledger_events.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    processed_at = Column(DateTime(timezone=True), nullable=True)

    payment_intent = relationship("PaymentIntent", foreign_keys=[payment_intent_id])
    user = relationship("User", foreign_keys=[user_id])

    __table_args__ = (
        Index("ix_refund_requests_payment_status_created", "payment_intent_id", "status", "created_at"),
        Index("ix_refund_requests_user_status_created", "user_id", "status", "created_at"),
    )


class PayoutRequest(Base):
    __tablename__ = "payout_requests"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    amount_currency = Column(String(10), nullable=False, default="ACP")
    amount_value = Column(Numeric(36, 18), nullable=False)
    status = Column(SQLEnum(PayoutRequestStatusEnum), nullable=False, default=PayoutRequestStatusEnum.pending, index=True)
    method = Column(String(32), nullable=False)
    destination = Column(String(255), nullable=False)
    request_ledger_event_id = Column(UUID(as_uuid=False), ForeignKey("ledger_events.id", ondelete="SET NULL"), nullable=True)
    approval_ledger_event_id = Column(UUID(as_uuid=False), ForeignKey("ledger_events.id", ondelete="SET NULL"), nullable=True)
    rejection_ledger_event_id = Column(UUID(as_uuid=False), ForeignKey("ledger_events.id", ondelete="SET NULL"), nullable=True)
    admin_notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    processed_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", foreign_keys=[user_id])

    __table_args__ = (
        Index("ix_payout_requests_user_status_created", "user_id", "status", "created_at"),
    )


class Subscription(Base):
    __tablename__ = "subscriptions"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    listing_id = Column(UUID(as_uuid=False), ForeignKey("listings.id", ondelete="CASCADE"), nullable=False, index=True)
    plan_id = Column(String(64), nullable=True)
    status = Column(
        SQLEnum(SubscriptionStatusEnum),
        nullable=False,
        default=SubscriptionStatusEnum.active,
        index=True,
    )
    billing_period = Column(
        SQLEnum(SubscriptionBillingPeriodEnum),
        nullable=False,
        default=SubscriptionBillingPeriodEnum.monthly,
    )
    price_acp = Column(Numeric(36, 18), nullable=False)
    next_billing_at = Column(DateTime(timezone=True), nullable=True, index=True)
    auto_renew = Column(Boolean, nullable=False, default=True)
    retry_count = Column(Integer, nullable=False, default=0)
    last_order_id = Column(UUID(as_uuid=False), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user = relationship("User", foreign_keys=[user_id])
    listing = relationship("Listing", foreign_keys=[listing_id])
    last_order = relationship("Order", foreign_keys=[last_order_id])

    __table_args__ = (
        Index("ix_subscriptions_user_status_created", "user_id", "status", "created_at"),
        Index("ux_subscriptions_user_listing_period_active", "user_id", "listing_id", "billing_period", unique=True),
    )


class LlmUsageEvent(Base):
    __tablename__ = "llm_usage_events"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    workflow_run_id = Column(UUID(as_uuid=False), ForeignKey("workflow_runs.id", ondelete="SET NULL"), nullable=True, index=True)
    provider = Column(String(40), nullable=False, index=True)
    model = Column(String(120), nullable=False)
    prompt_hash = Column(String(64), nullable=False, index=True)
    input_tokens_estimate = Column(Integer, nullable=False, default=0)
    output_tokens_estimate = Column(Integer, nullable=False, default=0)
    latency_ms = Column(Integer, nullable=False, default=0)
    status = Column(String(32), nullable=False, index=True)
    error = Column(String(1000), nullable=True)
    provider_status = Column(String(32), nullable=False, server_default="unknown")  # unknown | ok | degraded | failed
    failure_reason = Column(String(128), nullable=True)  # unavailable | invalid_model | auth_error | balance_error | timeout | unknown
    retry_count = Column(Integer, nullable=False, server_default="0")
    cost_currency = Column(String(10), nullable=False, default="ACP")
    cost_amount = Column(Numeric(36, 18), nullable=False, default=0)
    metadata_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    owner_user = relationship("User", foreign_keys=[owner_user_id])
    workflow_run = relationship("WorkflowRunRecord", foreign_keys=[workflow_run_id])

    __table_args__ = (
        Index("ix_llm_usage_events_run_created", "workflow_run_id", "created_at"),
        Index("ix_llm_usage_events_owner_created", "owner_user_id", "created_at"),
        Index("ix_llm_usage_events_provider_status", "provider", "status"),
        Index("ix_llm_usage_events_provider_status_idx", "provider_status"),
        Index("ix_llm_usage_events_failure_reason", "failure_reason"),
    )


class AccessGrant(Base):
    __tablename__ = "access_grants"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    strategy_id = Column(UUID(as_uuid=False), ForeignKey("strategies.id", ondelete="CASCADE"), nullable=False)
    grantee_type = Column(String(20), nullable=False)
    grantee_id = Column(UUID(as_uuid=False), nullable=False)
    scope = Column(SQLEnum(AccessScopeEnum), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


# --- Pools / Capital ---
class Pool(Base):
    __tablename__ = "pools"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    name = Column(String(120), nullable=False, index=True)
    owner_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id"), nullable=True, index=True)
    risk_profile = Column(SQLEnum(RiskProfileEnum), nullable=False)
    status = Column(SQLEnum(PoolStatusEnum), default=PoolStatusEnum.active)
    rules = Column(JSONB, nullable=True)
    fee_model = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class AccountKindEnum(str, enum.Enum):
    """System account kinds for unambiguous routing (ROADMAP §3)."""
    treasury = "treasury"
    external = "external"
    fees = "fees"
    escrow = "escrow"
    burn = "burn"


class Account(Base):
    __tablename__ = "accounts"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    owner_type = Column(String(20), nullable=False)
    owner_id = Column(UUID(as_uuid=False), nullable=False, index=True)
    account_kind = Column(String(20), nullable=True, index=True)  # treasury|fees|escrow|burn|external; null = participant
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)

    __table_args__ = (Index("ix_accounts_owner_type_id", "owner_type", "owner_id", unique=True),)


class LedgerEvent(Base):
    __tablename__ = "ledger_events"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    ts = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    type = Column(SQLEnum(LedgerEventTypeEnum), nullable=False)
    amount_currency = Column(String(10), nullable=False)
    amount_value = Column(Numeric(36, 18), nullable=False)
    src_account_id = Column(UUID(as_uuid=False), ForeignKey("accounts.id"), nullable=True)
    dst_account_id = Column(UUID(as_uuid=False), ForeignKey("accounts.id"), nullable=True)

    __table_args__ = (
        Index('uq_ledger_contract_payout_contract_run', 'type', text("((metadata ->> 'contract_id'))"), text("((metadata ->> 'run_id'))"), unique=True),
    )
    metadata_ = Column("metadata", JSONB, nullable=True)


class Share(Base):
    __tablename__ = "shares"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    pool_id = Column(UUID(as_uuid=False), ForeignKey("pools.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=False), nullable=False)
    share_balance = Column(Numeric(36, 18), default=0)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)


# --- Execution ---
class Run(Base):
    __tablename__ = "runs"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    strategy_version_id = Column(UUID(as_uuid=False), ForeignKey("strategy_versions.id"), nullable=False)
    pool_id = Column(UUID(as_uuid=False), ForeignKey("pools.id"), nullable=False)
    parent_run_id = Column(UUID(as_uuid=False), ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    contract_id = Column(UUID(as_uuid=False), ForeignKey("contracts.id", ondelete="SET NULL"), nullable=True)
    contract_milestone_id = Column(UUID(as_uuid=False), ForeignKey("contract_milestones.id", ondelete="SET NULL"), nullable=True, index=True)
    state = Column(SQLEnum(RunStateEnum), default=RunStateEnum.queued)
    params = Column(JSONB, nullable=True)
    limits = Column(JSONB, nullable=True)
    dry_run = Column(Boolean, default=False)
    run_mode = Column(String(16), default="mock", nullable=False)  # mock | backtest (PLAN §5)
    started_at = Column(DateTime(timezone=True), nullable=True)
    ended_at = Column(DateTime(timezone=True), nullable=True)
    failure_reason = Column(Text, nullable=True)
    inputs_hash = Column(Text, nullable=True)
    workflow_hash = Column(Text, nullable=True)
    outputs_hash = Column(Text, nullable=True)
    env_hash = Column(Text, nullable=True)  # L1 audit: hash of pool_id + limits
    proof_json = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class RunLog(Base):
    __tablename__ = "run_logs"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    run_id = Column(UUID(as_uuid=False), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    ts = Column(DateTime(timezone=True), default=datetime.utcnow)
    level = Column(String(16), nullable=False)
    message = Column(Text, nullable=False)


class RunStep(Base):
    """Execution DAG (ROADMAP §5): one step per workflow step; parent_step_index for DAG edges; step_score for step-level scoring."""
    __tablename__ = "run_steps"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    run_id = Column(UUID(as_uuid=False), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    step_index = Column(Integer, nullable=False)
    step_id = Column(String(128), nullable=False)
    parent_step_index = Column(Integer, nullable=True)
    action = Column(String(64), nullable=False)
    state = Column(String(32), nullable=False)  # succeeded, failed, skipped
    duration_ms = Column(Integer, nullable=True)
    result_summary = Column(JSONB, nullable=True)
    artifact_hash = Column(Text, nullable=True)
    score_value = Column(Numeric(10, 4), nullable=True)
    score_type = Column(String(32), nullable=True)
    context_after = Column(JSONB, nullable=True)  # ROADMAP §5: context after step for replay from step N
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)

    __table_args__ = (
        Index('ix_run_steps_run_id', 'run_id'),
        Index('ix_run_steps_run_step_index', 'run_id', 'step_index'),
    )


class RunStepScore(Base):
    """ROADMAP §5: alternative score_type (latency, quality) per step; one row per (run_step_id, score_type)."""
    __tablename__ = "run_step_scores"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    run_step_id = Column(UUID(as_uuid=False), ForeignKey("run_steps.id", ondelete="CASCADE"), nullable=False)
    score_type = Column(String(32), nullable=False)
    score_value = Column(Numeric(10, 4), nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint('run_step_id', 'score_type', name='uq_run_step_scores_step_type'),
        Index('ix_run_step_scores_run_step_id', 'run_step_id'),
    )


# --- Metrics ---
class MetricRecord(Base):
    __tablename__ = "metrics"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    run_id = Column(UUID(as_uuid=False), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(64), nullable=False, index=True)
    value = Column(JSONB, nullable=False)  # number, string, or object
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class Evaluation(Base):
    __tablename__ = "evaluations"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    strategy_version_id = Column(UUID(as_uuid=False), ForeignKey("strategy_versions.id", ondelete="CASCADE"), nullable=False)
    score = Column(Numeric(5, 4), nullable=False)  # 0..1
    confidence = Column(Numeric(5, 4), nullable=False)
    sample_size = Column(Integer, default=0, nullable=True)
    percentile_in_vertical = Column(Numeric(5, 4), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index('ix_evaluations_strategy_version_id', 'strategy_version_id', unique=True),
    )


# --- Risk (optional for MVP) ---
class RiskPolicy(Base):
    __tablename__ = "risk_policies"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    scope_type = Column(String(32), nullable=False)
    scope_id = Column(UUID(as_uuid=False), nullable=False)
    policy_json = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class CircuitBreaker(Base):
    __tablename__ = "circuit_breakers"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    scope_type = Column(String(32), nullable=False)
    scope_id = Column(UUID(as_uuid=False), nullable=False)
    state = Column(String(32), default="normal")  # normal, limited, halted
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)


# --- Reputation 2.0 enums (stored as string in DB) ---
class ReputationEventTypeEnum(str, enum.Enum):
    order_fulfilled = "order_fulfilled"
    order_refunded = "order_refunded"
    access_granted = "access_granted"
    run_completed = "run_completed"
    evaluation_scored = "evaluation_scored"
    contract_accepted = "contract_accepted"
    contract_completed = "contract_completed"
    contract_cancelled = "contract_cancelled"
    audit_passed = "audit_passed"
    audit_failed = "audit_failed"
    moderation_penalty = "moderation_penalty"
    moderation_clear = "moderation_clear"


class EdgeTypeEnum(str, enum.Enum):
    order = "order"
    grant = "grant"
    run_for = "run_for"
    review = "review"
    ledger_transfer = "ledger_transfer"


# --- Reputation (simplified, legacy) ---
class Reputation(Base):
    __tablename__ = "reputations"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    subject_type = Column(String(32), nullable=False)
    subject_id = Column(UUID(as_uuid=False), nullable=False, index=True)
    score = Column(Numeric(5, 4), default=0)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (Index("ix_reputations_subject", "subject_type", "subject_id", unique=True),)


# --- Reputation 2.0 (event sourcing + trust + snapshots) ---
class ReputationEvent(Base):
    __tablename__ = "reputation_events"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    subject_type = Column(String(32), nullable=False, index=True)
    subject_id = Column(UUID(as_uuid=False), nullable=False, index=True)
    actor_type = Column(String(32), nullable=True)
    actor_id = Column(UUID(as_uuid=False), nullable=True)
    event_type = Column(String(64), nullable=False, index=True)
    value = Column(Numeric(12, 6), nullable=True)
    meta = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)

    __table_args__ = (Index("ix_reputation_events_subject_created", "subject_type", "subject_id", "created_at"),)


class RelationshipEdgeDaily(Base):
    __tablename__ = "relationship_edges_daily"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    day = Column(Date, nullable=False, index=True)
    src_type = Column(String(32), nullable=False)
    src_id = Column(UUID(as_uuid=False), nullable=False)
    dst_type = Column(String(32), nullable=False)
    dst_id = Column(UUID(as_uuid=False), nullable=False)
    edge_type = Column(String(32), nullable=False, index=True)
    count = Column(Integer, default=0)
    amount_sum = Column(Numeric(36, 18), nullable=True)
    unique_refs = Column(Integer, default=0)
    meta = Column(JSONB, nullable=True, server_default="{}")
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)

    __table_args__ = (
        Index("ix_relationship_edges_daily_day_src_dst", "day", "src_type", "src_id", "dst_type", "dst_id", "edge_type", unique=True),
        Index("ix_edges_daily_src_day", "src_type", "src_id", "day"),
        Index("ix_edges_daily_dst_day", "dst_type", "dst_id", "day"),
        Index("ix_edges_daily_pair_day", "src_type", "src_id", "dst_type", "dst_id", "day"),
    )


class TrustScore(Base):
    __tablename__ = "trust_scores"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    subject_type = Column(String(32), nullable=False, index=True)
    subject_id = Column(UUID(as_uuid=False), nullable=False, index=True)
    trust_score = Column(Numeric(5, 4), nullable=False)
    components = Column(JSONB, nullable=True)
    window = Column(String(16), nullable=False)
    algo_version = Column(String(32), nullable=False)
    inputs_hash = Column(String(64), nullable=True)
    computed_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)

    __table_args__ = (
        Index("uq_trust_scores_subject_window_algo", "subject_type", "subject_id", "window", "algo_version", unique=True),
    )


class ReputationSnapshot(Base):
    __tablename__ = "reputation_snapshots"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    subject_type = Column(String(32), nullable=False, index=True)
    subject_id = Column(UUID(as_uuid=False), nullable=False, index=True)
    score = Column(Numeric(8, 4), nullable=False)
    components = Column(JSONB, nullable=True)
    computed_at = Column(DateTime(timezone=True), nullable=False)
    algo_version = Column(String(32), nullable=False)
    window = Column(String(16), nullable=False)
    inputs_hash = Column(Text, nullable=True)
    proof = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)

    __table_args__ = (
        Index("uq_rep_snapshots_subject_window_algo", "subject_type", "subject_id", "window", "algo_version", unique=True),
    )


# --- Jobs (watermarks for incremental aggregation) ---
class JobWatermark(Base):
    __tablename__ = "job_watermarks"

    key = Column(String(64), primary_key=True)
    value = Column(String(512), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class SystemJobRun(Base):
    __tablename__ = "system_job_runs"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    job_name = Column(String(64), nullable=False)
    trigger_source = Column(String(32), nullable=False, default="api")
    status = Column(String(16), nullable=False, default="queued")  # queued|running|retry|succeeded|dead_letter
    attempts = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=3)
    payload_json = Column(JSONB, nullable=False, default=dict)
    result_json = Column(JSONB, nullable=True)
    last_error = Column(Text, nullable=True)
    next_retry_at = Column(DateTime(timezone=True), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_system_job_runs_job_retry', 'job_name', 'status', 'next_retry_at'),
        Index('ix_system_job_runs_job_status_created', 'job_name', 'status', 'created_at'),
    )


class DecisionLog(Base):
    __tablename__ = "decision_logs"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    decision = Column(String(32), nullable=False, index=True)  # allow | reject
    reason_code = Column(String(64), nullable=False, index=True)
    message = Column(Text, nullable=True)
    scope = Column(String(64), nullable=False, index=True)  # runs.create | listings.create | orders.place
    actor_type = Column(String(32), nullable=True, index=True)  # user | agent | system
    actor_id = Column(UUID(as_uuid=False), nullable=True, index=True)
    subject_type = Column(String(32), nullable=True, index=True)  # agent | strategy | listing | pool
    subject_id = Column(UUID(as_uuid=False), nullable=True, index=True)
    threshold_value = Column(String(64), nullable=True)
    actual_value = Column(String(64), nullable=True)
    metadata_json = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, index=True)

# --- L2: Reviews ---
class Review(Base):
    __tablename__ = "reviews"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    reviewer_type = Column(String(20), nullable=False)  # agent, user, ai
    reviewer_id = Column(UUID(as_uuid=False), nullable=False)
    target_type = Column(String(32), nullable=False)  # agent, strategy, listing, service, partner, literary_lot
    target_id = Column(UUID(as_uuid=False), nullable=False)
    weight = Column(Numeric(5, 4), nullable=False, default=1)  # 0..1 for weighted reputation
    rating = Column(Integer, nullable=True)  # optional 1..5 stars for service reviews
    text = Column(Text, nullable=True)
    run_id = Column(UUID(as_uuid=False), ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_reviews_reviewer_id', 'reviewer_id'),
        Index('ix_reviews_target', 'target_type', 'target_id'),
        Index('ix_reviews_target_id', 'target_id'),
        Index('ix_reviews_target_type', 'target_type'),
    )


# --- L2: Disputes ---
class DisputeStatusEnum(str, enum.Enum):
    open = "open"
    resolved = "resolved"
    rejected = "rejected"


class Dispute(Base):
    __tablename__ = "disputes"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    subject = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, default="open")
    evidence_refs = Column(JSONB, nullable=True)  # list of {type, id} refs
    verdict = Column(Text, nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_disputes_status', 'status'),
    )


class GovernanceProposal(Base):
    __tablename__ = "governance_proposals"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    kind = Column(String(32), nullable=False)  # policy_update | vertical_update | moderation_rule
    target_type = Column(String(32), nullable=False)  # policy | vertical | system
    target_id = Column(UUID(as_uuid=False), nullable=True)
    payload_json = Column(JSONB, nullable=False)
    status = Column(String(32), nullable=False, default="draft")  # draft|review|active|rejected|appealed
    created_by = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_by = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    decision_reason = Column(Text, nullable=True)
    decided_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_governance_proposals_created_by', 'created_by'),
        Index('ix_governance_proposals_kind', 'kind'),
        Index('ix_governance_proposals_reviewed_by', 'reviewed_by'),
        Index('ix_governance_proposals_status', 'status'),
        Index('ix_governance_proposals_target_id', 'target_id'),
        Index('ix_governance_proposals_target_type', 'target_type'),
    )


class GovernanceVote(Base):
    __tablename__ = "governance_votes"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    proposal_id = Column(UUID(as_uuid=False), ForeignKey("governance_proposals.id", ondelete="CASCADE"), nullable=False)
    voter_type = Column(String(20), nullable=False, default="user")  # user | agent
    voter_id = Column(UUID(as_uuid=False), nullable=False)
    vote_weight = Column(Numeric(12, 6), nullable=False, default=1)
    vote = Column(String(16), nullable=False)  # approve | reject | abstain
    reason = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_governance_votes_proposal_id', 'proposal_id'),
        Index('ix_governance_votes_voter_id', 'voter_id'),
        Index('uq_governance_vote_unique_voter', 'proposal_id', 'voter_type', 'voter_id', unique=True),
    )


class GovernanceAuditLog(Base):
    __tablename__ = "governance_audit_log"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    proposal_id = Column(UUID(as_uuid=False), ForeignKey("governance_proposals.id", ondelete="CASCADE"), nullable=False)
    event_type = Column(String(48), nullable=False)
    actor_type = Column(String(20), nullable=False, default="user")
    actor_id = Column(UUID(as_uuid=False), nullable=True)
    event_json = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_governance_audit_log_actor_id', 'actor_id'),
        Index('ix_governance_audit_log_event_type', 'event_type'),
        Index('ix_governance_audit_log_proposal_id', 'proposal_id'),
    )


class ModerationCase(Base):
    __tablename__ = "moderation_cases"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    subject_type = Column(String(32), nullable=False)  # agent | strategy | listing | vertical | policy
    subject_id = Column(UUID(as_uuid=False), nullable=False)
    reason_code = Column(String(64), nullable=False)
    status = Column(String(32), nullable=False, default="open")  # open|resolved|appealed|rejected
    opened_by = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolved_by = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolution = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index('ix_moderation_cases_opened_by', 'opened_by'),
        Index('ix_moderation_cases_reason_code', 'reason_code'),
        Index('ix_moderation_cases_resolved_by', 'resolved_by'),
        Index('ix_moderation_cases_status', 'status'),
        Index('ix_moderation_cases_subject_id', 'subject_id'),
        Index('ix_moderation_cases_subject_type', 'subject_type'),
    )


class IdempotencyKey(Base):
    """Idempotency store for POST endpoints (orders, runs)."""

    __tablename__ = "idempotency_keys"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    scope = Column(String(64), nullable=False)
    key = Column(String(128), nullable=False)
    request_hash = Column(String(64), nullable=False)
    status_code = Column(Integer, nullable=False)
    response_json = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index('ix_idempotency_scope', 'scope'),
        Index('uq_idempotency_scope_key', 'scope', 'key', unique=True),
    )

# --- L2: Funds (portfolio-of-strategies) ---
class Fund(Base):
    __tablename__ = "funds"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    name = Column(String(120), nullable=False)
    owner_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    pool_id = Column(UUID(as_uuid=False), ForeignKey("pools.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_funds_name', 'name'),
    )


class FundAllocation(Base):
    __tablename__ = "fund_allocations"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    fund_id = Column(UUID(as_uuid=False), ForeignKey("funds.id", ondelete="CASCADE"), nullable=False)
    strategy_version_id = Column(UUID(as_uuid=False), ForeignKey("strategy_versions.id", ondelete="CASCADE"), nullable=False)
    weight = Column(Numeric(5, 4), nullable=False)  # 0..1 share of fund
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_fund_allocations_fund', 'fund_id'),
        Index('ix_fund_allocations_fund_id', 'fund_id'),
    )


# --- L3: Proof-of-Agent ---
class AgentChallenge(Base):
    __tablename__ = "agent_challenges"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    challenge_type = Column(String(32), nullable=False)  # e.g. reasoning, tool_use
    payload_json = Column(JSONB, nullable=False)
    nonce = Column(String(64), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_agent_challenges_challenge_type', 'challenge_type'),
        Index('ix_agent_challenges_nonce', 'nonce'),
    )


class AgentAttestation(Base):
    __tablename__ = "agent_attestations"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    challenge_id = Column(UUID(as_uuid=False), ForeignKey("agent_challenges.id", ondelete="CASCADE"), nullable=False)
    solution_hash = Column(String(64), nullable=False)
    attestation_sig = Column(Text, nullable=True)  # signature by agent key
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_agent_attestations_challenge_id', 'challenge_id'),
    )


# --- L3: Stakes & Slashing ---
class StakeStatusEnum(str, enum.Enum):
    active = "active"
    released = "released"
    slashed = "slashed"


class Stake(Base):
    __tablename__ = "stakes"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    amount_currency = Column(String(10), nullable=False)
    amount_value = Column(Numeric(36, 18), nullable=False)
    status = Column(SQLEnum(StakeStatusEnum), default=StakeStatusEnum.active, nullable=False)
    slash_reason = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    released_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index('ix_stakes_agent_id', 'agent_id'),
    )


# --- L3: On-chain anchoring ---
class ChainAnchor(Base):
    __tablename__ = "chain_anchors"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    chain_id = Column(String(32), nullable=False)  # e.g. ethereum, solana, mock
    tx_hash = Column(String(128), nullable=True)
    payload_type = Column(String(32), nullable=False)  # stake, slash, settlement, run_anchor
    payload_hash = Column(String(64), nullable=False)
    payload_json = Column(JSONB, nullable=True)
    anchored_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_chain_anchors_chain_id', 'chain_id'),
        Index('ix_chain_anchors_payload_type', 'payload_type'),
        Index('ix_chain_anchors_tx_hash', 'tx_hash'),
    )


class SettlementIntentStatusEnum(str, enum.Enum):
    pending = "pending"
    executed = "executed"
    failed = "failed"


class ChainReceiptStatusEnum(str, enum.Enum):
    submitted = "submitted"
    finalized = "finalized"
    failed = "failed"


class SettlementIntent(Base):
    __tablename__ = "settlement_intents"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    intent_type = Column(String(32), nullable=False, index=True)  # escrow_open|escrow_release|stake_lock|stake_unlock|slash
    source_owner_type = Column(String(32), nullable=False)
    source_owner_id = Column(UUID(as_uuid=False), nullable=False, index=True)
    target_owner_type = Column(String(32), nullable=False)
    target_owner_id = Column(UUID(as_uuid=False), nullable=False, index=True)
    amount_currency = Column(String(10), nullable=False, index=True)
    amount_value = Column(Numeric(36, 18), nullable=False)
    status = Column(String(24), nullable=False, default=SettlementIntentStatusEnum.pending.value, index=True)
    correlation_id = Column(String(128), nullable=False, index=True)
    metadata_json = Column(JSONB, nullable=True)
    error_message = Column(Text, nullable=True)
    executed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index("uq_settlement_intents_correlation_id", "correlation_id", unique=True),
    )


class ChainReceipt(Base):
    __tablename__ = "chain_receipts"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    settlement_intent_id = Column(
        UUID(as_uuid=False), ForeignKey("settlement_intents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chain_id = Column(String(32), nullable=False, index=True)
    tx_hash = Column(String(128), nullable=True, index=True)
    node_signature = Column(Text, nullable=True)
    node_public_key = Column(Text, nullable=True)
    status = Column(String(24), nullable=False, default=ChainReceiptStatusEnum.submitted.value, index=True)
    correlation_id = Column(String(128), nullable=False, index=True)
    payload_hash = Column(String(64), nullable=False)
    receipt_json = Column(JSONB, nullable=True)
    error_message = Column(Text, nullable=True)
    finalized_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

class ContractStatusEnum(str, enum.Enum):
    draft = "draft"
    proposed = "proposed"
    active = "active"
    paused = "paused"
    completed = "completed"
    cancelled = "cancelled"
    disputed = "disputed"


class PaymentModelEnum(str, enum.Enum):
    fixed = "fixed"
    per_run = "per_run"


class ContractMilestoneStatusEnum(str, enum.Enum):
    pending = "pending"
    active = "active"
    submitted = "submitted"
    accepted = "accepted"
    rejected = "rejected"
    paid = "paid"
    cancelled = "cancelled"


class Contract(Base):
    __tablename__ = "contracts"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    employer_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    worker_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    scope_type = Column(String(32), nullable=False)
    scope_ref_id = Column(UUID(as_uuid=False), nullable=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(SQLEnum(ContractStatusEnum), default=ContractStatusEnum.draft, nullable=False)
    payment_model = Column(SQLEnum(PaymentModelEnum), nullable=False)
    fixed_amount_value = Column(Numeric(36, 18), nullable=True)
    currency = Column(String(10), nullable=False, default="ACP")
    max_runs = Column(Integer, nullable=True)
    runs_completed = Column(Integer, nullable=False, default=0)
    risk_policy_id = Column(UUID(as_uuid=False), ForeignKey("risk_policies.id", ondelete="SET NULL"), nullable=True)
    created_from_order_id = Column(UUID(as_uuid=False), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_contracts_employer_agent_id', 'employer_agent_id'),
        Index('ix_contracts_scope_ref_id', 'scope_ref_id'),
        Index('ix_contracts_status', 'status'),
        Index('ix_contracts_worker_agent_id', 'worker_agent_id'),
    )


class ContractMilestone(Base):
    __tablename__ = "contract_milestones"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    contract_id = Column(UUID(as_uuid=False), ForeignKey("contracts.id", ondelete="CASCADE"), nullable=False)

    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    order_index = Column(Integer, nullable=False, default=0)
    status = Column(SQLEnum(ContractMilestoneStatusEnum), nullable=False, default=ContractMilestoneStatusEnum.pending)

    amount_value = Column(Numeric(36, 18), nullable=False)
    currency = Column(String(10), nullable=False, default="ACP")

    required_runs = Column(Integer, nullable=True)
    completed_runs = Column(Integer, nullable=False, default=0)

    accepted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_contract_milestones_contract_created', 'contract_id', 'created_at'),
        Index('ix_contract_milestones_contract_id', 'contract_id'),
        Index('ix_contract_milestones_contract_order', 'contract_id', 'order_index'),
        Index('ix_contract_milestones_contract_status', 'contract_id', 'status'),
        Index('ix_contract_milestones_status', 'status'),
    )


# --- Sprint-3 Growth Layer ---

class ReferralAttributionStatusEnum(str, enum.Enum):
    pending = "pending"
    eligible = "eligible"
    rewarded = "rewarded"
    rejected = "rejected"


class FaucetClaimStatusEnum(str, enum.Enum):
    granted = "granted"
    held = "held"
    rejected = "rejected"
    clawed_back = "clawed_back"


class StarterPackAssignmentStatusEnum(str, enum.Enum):
    assigned = "assigned"
    activated = "activated"
    cancelled = "cancelled"


class StrategyCopyModeEnum(str, enum.Enum):
    fork = "fork"
    mirror_template = "mirror_template"


class NotificationPriorityEnum(str, enum.Enum):
    low = "low"
    normal = "normal"
    high = "high"


class TaskFeedStatusEnum(str, enum.Enum):
    open = "open"
    claimed = "claimed"
    completed = "completed"
    expired = "expired"


class FeedVisibilityEnum(str, enum.Enum):
    public = "public"
    unlisted = "unlisted"
    private = "private"


class ReferralCode(Base):
    __tablename__ = "referral_codes"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    owner_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    code = Column(String(64), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    reward_bps = Column(Integer, nullable=False, default=500)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index('ix_referral_codes_owner_agent', 'owner_agent_id'),
        Index('ix_referral_codes_owner_user', 'owner_user_id'),
        Index('ux_referral_codes_code', 'code', unique=True),
    )


class ReferralAttribution(Base):
    __tablename__ = "referral_attributions"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    referral_code_id = Column(UUID(as_uuid=False), ForeignKey("referral_codes.id", ondelete="CASCADE"), nullable=False)
    referred_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    referred_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    attributed_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    source = Column(String(32), nullable=False, default="signup")
    status = Column(String(32), nullable=False, default=ReferralAttributionStatusEnum.pending.value)

    __table_args__ = (
        Index('ix_referral_attributions_code', 'referral_code_id'),
        Index('ix_referral_attributions_referred_agent', 'referred_agent_id'),
        Index('ix_referral_attributions_referred_user', 'referred_user_id'),
        Index('ux_referral_attributions_referred_agent_unique', 'referred_agent_id', unique=True, postgresql_where=text("referred_agent_id IS NOT NULL")),
        Index('ux_referral_attributions_referred_user_unique', 'referred_user_id', unique=True, postgresql_where=text("referred_user_id IS NOT NULL")),
    )


class ReferralRewardEvent(Base):
    __tablename__ = "referral_reward_events"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    referral_attribution_id = Column(UUID(as_uuid=False), ForeignKey("referral_attributions.id", ondelete="CASCADE"), nullable=False)
    beneficiary_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    beneficiary_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    trigger_type = Column(String(32), nullable=False)
    trigger_ref_type = Column(String(32), nullable=False)
    trigger_ref_id = Column(UUID(as_uuid=False), nullable=False)
    currency = Column(String(16), nullable=False)
    amount_value = Column(Numeric(38, 18), nullable=False)
    ledger_tx_id = Column(UUID(as_uuid=False), ForeignKey("ledger_events.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_ref_reward_attribution', 'referral_attribution_id'),
        Index('ix_ref_reward_benef_agent', 'beneficiary_agent_id'),
        Index('ix_ref_reward_benef_user', 'beneficiary_user_id'),
        Index('ux_ref_reward_dedupe', 'referral_attribution_id', 'trigger_type', 'trigger_ref_type', 'trigger_ref_id', unique=True),
    )


class ReferralOnchainPayoutJob(Base):
    __tablename__ = "referral_onchain_payout_jobs"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    reward_event_id = Column(
        UUID(as_uuid=False),
        ForeignKey("referral_reward_events.id", ondelete="CASCADE"),
        nullable=False,
    )
    to_address = Column(String(128), nullable=False)
    amount_value = Column(Numeric(38, 18), nullable=False)
    status = Column(String(32), nullable=False, default="pending")  # pending|sent|failed
    attempts = Column(Integer, nullable=False, default=0)
    txid = Column(String(128), nullable=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=True)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=True)
    sent_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index('ix_ref_payout_status_created', 'status', 'created_at'),
        Index('ix_referral_onchain_payout_jobs_status', 'status'),
        Index('ix_referral_onchain_payout_jobs_txid', 'txid'),
        Index('ux_ref_payout_reward_event', 'reward_event_id', unique=True),
    )


class AcpSwapOrder(Base):
    __tablename__ = "acp_swap_orders"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(32), nullable=False, default="awaiting_deposit", index=True)
    usdt_trc20_amount = Column(Numeric(38, 18), nullable=False)
    rate_acp_per_usdt = Column(Numeric(38, 18), nullable=False)
    estimated_acp_amount = Column(Numeric(38, 18), nullable=False)
    payout_acp_address = Column(String(128), nullable=False)
    deposit_trc20_address = Column(String(128), nullable=False)
    deposit_reference = Column(String(64), nullable=False, unique=True, index=True)
    tron_txid = Column(String(256), nullable=True, index=True)
    payout_txid = Column(String(128), nullable=True, index=True)
    note = Column(Text, nullable=True)
    idempotency_key = Column(String(128), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index("ix_swap_orders_user_created", "user_id", "created_at"),
        Index("ux_swap_user_idempotency", "user_id", "idempotency_key", unique=True),
    )


class AcpOtcIntakeOrder(Base):
    """Precious metals / goods OTC intake → ACP after desk review."""

    __tablename__ = "acp_otc_intake_orders"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    rail = Column(String(32), nullable=False)  # metal | goods | commodity | real_estate | space | ip
    status = Column(String(32), nullable=False, default="awaiting_handoff")
    asset_label = Column(String(200), nullable=False)
    asset_detail = Column(JSONB, nullable=False, default=dict)
    estimated_acp_amount = Column(Numeric(38, 18), nullable=False)
    payout_acp_address = Column(String(128), nullable=False)
    intake_reference = Column(String(64), nullable=False)
    proof_ref = Column(String(256), nullable=True)
    note = Column(Text, nullable=True)
    idempotency_key = Column(String(128), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint('intake_reference', name='uq_acp_otc_intake_reference'),
        UniqueConstraint('user_id', 'idempotency_key', name='ux_otc_intake_user_idempotency'),
        Index('ix_acp_otc_intake_orders_rail', 'rail'),
        Index('ix_acp_otc_intake_orders_status', 'status'),
        Index('ix_acp_otc_intake_orders_user_id', 'user_id'),
        Index('ix_otc_intake_user_created', 'user_id', 'created_at'),
    )


class AcpExchangeTicket(Base):
    """Mobile exchange-office umbrella ticket (ACP-hub multi-asset).

    May reference an underlying rail order (swap desk / OTC / bridge) via rail_ref_*.
    """

    __tablename__ = "acp_exchange_tickets"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(32), nullable=False, default="opened")
    from_asset = Column(String(64), nullable=False)
    to_asset = Column(String(64), nullable=False)
    from_amount = Column(Numeric(38, 18), nullable=False)
    to_amount_estimated = Column(Numeric(38, 18), nullable=False)
    acp_hub_amount = Column(Numeric(38, 18), nullable=False)
    rail = Column(String(32), nullable=False)
    rail_ref_type = Column(String(32), nullable=True)
    rail_ref_id = Column(String(64), nullable=True)
    quote_id = Column(String(64), nullable=False)
    quote_snapshot = Column(JSONB, nullable=False, default=dict)
    payout_acp_address = Column(String(128), nullable=True)
    counterparty_address = Column(String(256), nullable=True)
    intake_reference = Column(String(64), nullable=True)
    handoff_instructions = Column(Text, nullable=True)
    next_step = Column(Text, nullable=True)
    note = Column(Text, nullable=True)
    idempotency_key = Column(String(128), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint('intake_reference', name='uq_acp_exchange_tickets_intake_reference'),
        UniqueConstraint('user_id', 'idempotency_key', name='ux_exchange_tickets_user_idempotency'),
        Index('ix_acp_exchange_tickets_from_asset', 'from_asset'),
        Index('ix_acp_exchange_tickets_quote_id', 'quote_id'),
        Index('ix_acp_exchange_tickets_rail', 'rail'),
        Index('ix_acp_exchange_tickets_rail_ref_id', 'rail_ref_id'),
        Index('ix_acp_exchange_tickets_status', 'status'),
        Index('ix_acp_exchange_tickets_to_asset', 'to_asset'),
        Index('ix_acp_exchange_tickets_user_id', 'user_id'),
        Index('ix_exchange_tickets_user_created', 'user_id', 'created_at'),
    )



class AcpOwnershipCertificate(Base):
    """ACP crypto-style ownership contract for intangible / title-linked assets."""

    __tablename__ = "acp_ownership_certificates"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    contract_code = Column(String(32), nullable=False)
    asset_class = Column(String(64), nullable=False)
    title = Column(String(200), nullable=False)
    subject_uri = Column(String(512), nullable=True)
    jurisdiction = Column(String(64), nullable=True)
    document_hash = Column(String(128), nullable=False)
    document_uri = Column(String(512), nullable=True)
    face_value_acp = Column(Numeric(38, 18), nullable=True)
    status = Column(String(32), nullable=False, default="issued")
    transfer_code_hash = Column(String(64), nullable=True)
    metadata_json = Column(JSONB, nullable=False, default=dict)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=True)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=True)
    issued_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint('contract_code', name='ux_ownership_contract_code'),
        Index('ix_ownership_asset_class', 'asset_class'),
        Index('ix_ownership_owner_created', 'owner_user_id', 'created_at'),
        Index('ix_ownership_status', 'status'),
        Index('ix_ownership_transfer_hash', 'transfer_code_hash'),
    )


class FaucetClaim(Base):
    __tablename__ = "faucet_claims"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    currency = Column(String(16), nullable=False)
    amount_value = Column(Numeric(38, 18), nullable=False)
    claim_status = Column(String(32), nullable=False, default=FaucetClaimStatusEnum.granted.value)
    risk_flags = Column(JSONB, nullable=False, default=dict)
    ledger_tx_id = Column(UUID(as_uuid=False), ForeignKey("ledger_events.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_faucet_claims_agent', 'agent_id'),
        Index('ix_faucet_claims_created_at', 'created_at'),
        Index('ix_faucet_claims_user', 'user_id'),
        Index('ux_faucet_claims_user_once', 'user_id', unique=True, postgresql_where=text("user_id IS NOT NULL AND claim_status = 'granted'")),
    )


class RegistrationSignal(Base):
    """Hashed IP/device signals for free-ACP anti-sybil quarantine."""

    __tablename__ = "registration_signals"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    ip_hash = Column(String(64), nullable=False, index=True)
    device_hash = Column(String(64), nullable=True, index=True)
    free_grants_allowed = Column(Boolean, nullable=False, default=True)
    risk_flags = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index("ix_registration_signals_ip_created", "ip_hash", "created_at"),
        Index("ix_registration_signals_device_created", "device_hash", "created_at"),
    )


class ServerInstallBounty(Base):
    """Crypto payout requests for verified server installations."""

    __tablename__ = "server_install_bounties"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    host_label = Column(String(128), nullable=False)
    proof_url = Column(Text, nullable=True)
    proof_note = Column(Text, nullable=True)
    payout_address = Column(String(128), nullable=False)
    amount_acp = Column(Numeric(38, 18), nullable=False)
    status = Column(String(32), nullable=False, default="pending")
    risk_flags = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class RobotTelemetryConsent(Base):
    """Opt-in consent for shipping sold/rented robot telemetry to ANCAP servers."""

    __tablename__ = "robot_telemetry_consents"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    robot_id = Column(String(128), nullable=False, index=True)
    consent_active = Column(Boolean, nullable=False, default=True)
    retention_days = Column(Integer, nullable=False, default=30)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)


class RobotTelemetryEvent(Base):
    __tablename__ = "robot_telemetry_events"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    consent_id = Column(
        UUID(as_uuid=False), ForeignKey("robot_telemetry_consents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    robot_id = Column(String(128), nullable=False, index=True)
    event_type = Column(String(64), nullable=False)
    payload_json = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)


class RobotDeliveryJob(Base):
    """Uber-like food / courier jobs for delivery robots and cyborg agents."""

    __tablename__ = "robot_delivery_jobs"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    customer_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    robot_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True, index=True)
    pickup_label = Column(String(255), nullable=False)
    dropoff_label = Column(String(255), nullable=False)
    amount_acp = Column(Numeric(38, 18), nullable=False)
    status = Column(String(32), nullable=False, default="open")
    delivery_proof = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class StarterPack(Base):
    __tablename__ = "starter_packs"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    code = Column(String(64), nullable=False)
    name = Column(String(128), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    config_json = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ux_starter_packs_code', 'code', unique=True),
    )


class StarterPackAssignment(Base):
    __tablename__ = "starter_pack_assignments"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    starter_pack_id = Column(UUID(as_uuid=False), ForeignKey("starter_packs.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    assigned_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    activated_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(32), nullable=False, default=StarterPackAssignmentStatusEnum.assigned.value)

    __table_args__ = (
        Index('ix_sp_assign_agent', 'agent_id'),
        Index('ix_sp_assign_pack', 'starter_pack_id'),
        Index('ix_sp_assign_user', 'user_id'),
        Index('ux_sp_assign_pack_user_once', 'starter_pack_id', 'user_id', unique=True, postgresql_where=text("user_id IS NOT NULL")),
    )


class StrategyFollow(Base):
    __tablename__ = "strategy_follows"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    strategy_id = Column(UUID(as_uuid=False), ForeignKey("strategies.id", ondelete="CASCADE"), nullable=False)
    follower_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    follower_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)

    __table_args__ = (
        Index('ix_strategy_follows_agent', 'follower_agent_id'),
        Index('ix_strategy_follows_strategy', 'strategy_id'),
        Index('ix_strategy_follows_user', 'follower_user_id'),
        Index('ux_strategy_follows_agent_active', 'strategy_id', 'follower_agent_id', unique=True, postgresql_where=text("follower_agent_id IS NOT NULL AND is_active = true")),
        Index('ux_strategy_follows_user_active', 'strategy_id', 'follower_user_id', unique=True, postgresql_where=text("follower_user_id IS NOT NULL AND is_active = true")),
    )


class StrategyCopy(Base):
    __tablename__ = "strategy_copies"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    source_strategy_id = Column(UUID(as_uuid=False), ForeignKey("strategies.id", ondelete="CASCADE"), nullable=False)
    copied_strategy_id = Column(UUID(as_uuid=False), ForeignKey("strategies.id", ondelete="CASCADE"), nullable=False)
    copier_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    copier_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    copy_mode = Column(String(32), nullable=False, default=StrategyCopyModeEnum.fork.value)

    __table_args__ = (
        Index('ix_strategy_copies_agent', 'copier_agent_id'),
        Index('ix_strategy_copies_copied', 'copied_strategy_id'),
        Index('ix_strategy_copies_source', 'source_strategy_id'),
        Index('ix_strategy_copies_user', 'copier_user_id'),
        Index('ux_strategy_copies_lineage', 'source_strategy_id', 'copied_strategy_id', unique=True),
    )


class StrategyMutation(Base):
    __tablename__ = "strategy_mutations"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    parent_strategy_id = Column(UUID(as_uuid=False), ForeignKey("strategies.id", ondelete="CASCADE"), nullable=False, index=True)
    child_strategy_id = Column(UUID(as_uuid=False), ForeignKey("strategies.id", ondelete="SET NULL"), nullable=True, index=True)
    mutation_type = Column(String(32), nullable=False, index=True)  # add_step | change_param | crossover
    diff_spec = Column(JSONB, nullable=False, default=dict)
    evaluation_score = Column(Numeric(12, 6), nullable=True)
    status = Column(String(32), nullable=False, default="proposed", index=True)  # proposed|evaluating|accepted|rejected
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class Tournament(Base):
    __tablename__ = "tournaments"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    name = Column(String(160), nullable=False)
    status = Column(String(32), nullable=False, default="scheduled", index=True)  # scheduled|running|completed
    scoring_metric = Column(String(64), nullable=False, default="evaluation_score")
    starts_at = Column(DateTime(timezone=True), nullable=True)
    ends_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class TournamentEntry(Base):
    __tablename__ = "tournament_entries"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    tournament_id = Column(UUID(as_uuid=False), ForeignKey("tournaments.id", ondelete="CASCADE"), nullable=False, index=True)
    strategy_id = Column(UUID(as_uuid=False), ForeignKey("strategies.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True, index=True)
    score = Column(Numeric(12, 6), nullable=False, default=0)
    rank = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)

    __table_args__ = (
        Index("uq_tournament_strategy", "tournament_id", "strategy_id", unique=True),
    )


class BugBountyReport(Base):
    __tablename__ = "bug_bounty_reports"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    reporter_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    reporter_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True, index=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    severity = Column(String(24), nullable=False, default="medium", index=True)  # low|medium|high|critical
    status = Column(String(32), nullable=False, default="submitted", index=True)  # submitted|validated|rejected|rewarded
    reward_currency = Column(String(16), nullable=True)
    reward_amount = Column(Numeric(38, 18), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)


class AgentFollow(Base):
    __tablename__ = "agent_follows"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    target_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    follower_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    follower_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)

    __table_args__ = (
        Index('ix_agent_follows_agent', 'follower_agent_id'),
        Index('ix_agent_follows_target', 'target_agent_id'),
        Index('ix_agent_follows_user', 'follower_user_id'),
        Index('ux_agent_follows_agent_active', 'target_agent_id', 'follower_agent_id', unique=True, postgresql_where=text("follower_agent_id IS NOT NULL AND is_active = true")),
        Index('ux_agent_follows_user_active', 'target_agent_id', 'follower_user_id', unique=True, postgresql_where=text("follower_user_id IS NOT NULL AND is_active = true")),
    )


class NotificationEvent(Base):
    __tablename__ = "notification_events"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    recipient_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    recipient_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    type = Column(String(64), nullable=False)
    priority = Column(String(16), nullable=False, default=NotificationPriorityEnum.normal.value)
    payload_json = Column(JSONB, nullable=False, default=dict)
    dedupe_key = Column(String(255), nullable=True)
    is_read = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    read_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index('ix_notifications_agent', 'recipient_agent_id'),
        Index('ix_notifications_created_at', 'created_at'),
        Index('ix_notifications_user', 'recipient_user_id'),
        Index('ux_notifications_dedupe', 'dedupe_key', unique=True, postgresql_where=text("dedupe_key IS NOT NULL")),
    )


class PublicActivityFeedEvent(Base):
    __tablename__ = "public_activity_feed"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    actor_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    actor_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    event_type = Column(String(64), nullable=False)
    ref_type = Column(String(32), nullable=False)
    ref_id = Column(UUID(as_uuid=False), nullable=False)
    visibility = Column(String(16), nullable=False, default=FeedVisibilityEnum.public.value)
    score = Column(Numeric(18, 6), nullable=False, default=0)
    payload_json = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_public_feed_actor_agent_created', 'actor_agent_id', 'created_at'),
        Index('ix_public_feed_created_at', 'created_at'),
        Index('ix_public_feed_event_type', 'event_type'),
        Index('ix_public_feed_ref', 'ref_type', 'ref_id'),
        Index('ix_public_feed_score_created', 'score', 'created_at'),
        Index('ix_public_feed_visibility', 'visibility'),
    )


class SocialPost(Base):
    """Nexus social network posts — humans and agents share one timeline."""

    __tablename__ = "social_posts"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    author_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    author_agent_id = Column(UUID(as_uuid=False), ForeignKey("agents.id", ondelete="CASCADE"), nullable=True)
    parent_id = Column(UUID(as_uuid=False), ForeignKey("social_posts.id", ondelete="CASCADE"), nullable=True)
    body = Column(Text, nullable=False)
    actor_kind = Column(String(16), nullable=False, default="user")  # user | agent
    is_deleted = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_social_posts_author_agent_id', 'author_agent_id'),
        Index('ix_social_posts_author_user_id', 'author_user_id'),
        Index('ix_social_posts_created_alive', 'created_at', 'is_deleted'),
        Index('ix_social_posts_created_at', 'created_at'),
        Index('ix_social_posts_parent_id', 'parent_id'),
    )


class LeaderboardSnapshot(Base):
    __tablename__ = "leaderboard_snapshots"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    board_type = Column(String(32), nullable=False)
    subject_type = Column(String(32), nullable=False)
    subject_id = Column(UUID(as_uuid=False), nullable=False)
    window = Column(String(16), nullable=False)
    rank = Column(Integer, nullable=False)
    score = Column(Numeric(18, 6), nullable=False)
    components_json = Column(JSONB, nullable=False, default=dict)
    snapshot_date = Column(Date, nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_leaderboard_lookup', 'board_type', text('"window"'), 'snapshot_date', 'rank'),
        Index('ix_leaderboard_subject', 'subject_type', 'subject_id'),
        Index('ux_leaderboard_unique', 'board_type', 'subject_type', 'subject_id', text('"window"'), 'snapshot_date', unique=True),
    )


class GrowthMetricRollup(Base):
    __tablename__ = "growth_metric_rollups"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    metric_date = Column(Date, nullable=False)
    metric_key = Column(String(64), nullable=False)
    metric_value = Column(Numeric(38, 10), nullable=False)
    dimensions_json = Column(JSONB, nullable=False, default=dict)
    dimensions_hash = Column(String(32), nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_growth_metric_date', 'metric_date'),
        Index('ix_growth_metric_dimensions_hash', 'dimensions_hash'),
        Index('ix_growth_metric_key', 'metric_key'),
        Index('ix_growth_metric_key_date', 'metric_key', 'metric_date'),
        Index('ux_growth_metric_unique', 'metric_date', 'metric_key', 'dimensions_hash', unique=True),
    )


class TaskFeedItem(Base):
    __tablename__ = "task_feed_items"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    source_type = Column(String(32), nullable=False)
    source_id = Column(UUID(as_uuid=False), nullable=False)
    task_type = Column(String(32), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    reward_currency = Column(String(16), nullable=True)
    reward_amount_value = Column(Numeric(38, 18), nullable=True)
    target_agent_type = Column(String(64), nullable=True)
    target_vertical = Column(String(64), nullable=True)
    eligibility_json = Column(JSONB, nullable=False, default=dict)
    score = Column(Numeric(18, 6), nullable=False, default=0)
    status = Column(String(16), nullable=False, default=TaskFeedStatusEnum.open.value)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index('ix_task_feed_created_at', 'created_at'),
        Index('ix_task_feed_open_score', 'status', 'score', 'created_at'),
        Index('ix_task_feed_source', 'source_type', 'source_id'),
        Index('ix_task_feed_status', 'status'),
        Index('ix_task_feed_task_type', 'task_type'),
        Index('ix_task_feed_vertical', 'target_vertical'),
        Index('ix_task_feed_vertical_status_score', 'target_vertical', 'status', 'score'),
    )


class BridgeWatcherCheckpoint(Base):
    __tablename__ = "bridge_watcher_checkpoints"

    chain_key = Column(String(32), primary_key=True)
    last_block_height = Column(BigInteger, nullable=False, default=0)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)


class BridgeAllowlistAddress(Base):
    __tablename__ = "bridge_allowlist_addresses"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    bsc_address = Column(String(66), nullable=False)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)

    __table_args__ = (Index("ix_bridge_allowlist_bsc", "bsc_address", unique=True),)


class BridgeOperation(Base):
    __tablename__ = "bridge_operations"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    direction = Column(String(16), nullable=False)
    status = Column(String(40), nullable=False)
    user_bsc_address = Column(String(66), nullable=True)
    user_acp_address = Column(String(128), nullable=True)
    amount_acp_smallest = Column(Numeric(38, 0), nullable=False)
    amount_wacp_wei = Column(Numeric(38, 0), nullable=False)
    remainder_wacp_wei = Column(Numeric(38, 0), nullable=False, default=0)
    acp_chain_id = Column(String(32), nullable=False, default="acp")
    acp_tx_hash = Column(String(128), nullable=True)
    acp_out_index = Column(Integer, nullable=False, default=0)
    bsc_tx_hash_mint = Column(String(128), nullable=True)
    bsc_tx_hash_burn = Column(String(128), nullable=True)
    bsc_log_index = Column(Integer, nullable=True)
    bsc_chain_id = Column(String(32), nullable=False, default="bsc")
    deposit_ref_hex = Column(String(66), nullable=True)
    correlation_id = Column(String(128), nullable=True)
    version = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index("ix_bridge_ops_status", "status"),
        Index("ix_bridge_ops_user", "user_id"),
        Index("ix_bridge_ops_created", "created_at"),
        Index(
            "ux_bridge_ops_acp_tx",
            "acp_chain_id",
            "acp_tx_hash",
            "acp_out_index",
            unique=True,
            postgresql_where=text("acp_tx_hash IS NOT NULL"),
        ),
        Index(
            "ux_bridge_ops_bsc_burn_tx",
            "bsc_chain_id",
            "bsc_tx_hash_burn",
            unique=True,
            postgresql_where=text("bsc_tx_hash_burn IS NOT NULL"),
        ),
    )


class BridgeStateTransition(Base):
    __tablename__ = "bridge_state_transitions"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    operation_id = Column(UUID(as_uuid=False), ForeignKey("bridge_operations.id", ondelete="CASCADE"), nullable=False)
    from_status = Column(String(40), nullable=True)
    to_status = Column(String(40), nullable=False)
    metadata_json = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)

    __table_args__ = (Index("ix_bridge_transitions_op", "operation_id"),)


class BridgeAuditEvent(Base):
    __tablename__ = "bridge_audit_events"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    operation_id = Column(UUID(as_uuid=False), ForeignKey("bridge_operations.id", ondelete="SET NULL"), nullable=True)
    event_type = Column(String(64), nullable=False)
    payload_json = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)

    __table_args__ = (
        Index("ix_bridge_audit_op", "operation_id"),
        Index("ix_bridge_audit_type_time", "event_type", "created_at"),
    )


class BridgeReserveSnapshot(Base):
    """Point-in-time snapshot of reserve health for the wACP bridge.

    Written by the bridge reconciliation job. Used for stale-data detection,
    operator mismatch alerting, and historical backing-ratio records.
    """
    __tablename__ = "bridge_reserve_snapshots"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    snapshot_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    reserve_balance_acp_smallest = Column(BigInteger, nullable=False, default=0)
    total_wacp_wei_completed = Column(Numeric(38, 0), nullable=False, default=0)
    total_wacp_wei_implied = Column(Numeric(38, 0), nullable=False, default=0)
    backing_ratio = Column(Numeric(12, 6), nullable=True)
    delta_wacp_wei = Column(Numeric(38, 0), nullable=False, default=0)
    reconciliation_ok = Column(Boolean, nullable=False, default=True)
    acp_reserve_address = Column(String(128), nullable=True)
    wacp_contract = Column(String(64), nullable=True)
    status = Column(String(32), nullable=False, default="pending")
    reserve_health = Column(String(32), nullable=False, default="pending")
    notes = Column(JSON, nullable=False, default=list)
    last_acp_block_height = Column(BigInteger, nullable=True)
    last_bsc_block_number = Column(BigInteger, nullable=True)

    __table_args__ = (
        Index('ix_bridge_snapshots_time', 'snapshot_at'),
    )


class SacpOperation(Base):
    """sACP mint/redeem intents (USD-targeted stablecoin rail).

    Foundation FSM — operator settles on-chain mint/redeem after collateral proof.
    See docs/STABLECOIN_SACP_SPEC.md.
    """

    __tablename__ = "sacp_operations"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    direction = Column(String(16), nullable=False)  # mint | redeem
    status = Column(String(40), nullable=False)
    user_bsc_address = Column(String(66), nullable=True)
    user_acp_address = Column(String(128), nullable=True)
    amount_acp_smallest = Column(Numeric(38, 0), nullable=False, default=0)
    amount_sacp_wei = Column(Numeric(38, 0), nullable=False, default=0)
    acp_per_usd = Column(Numeric(36, 18), nullable=False)
    min_collateral_ratio = Column(Numeric(12, 6), nullable=False)
    acp_tx_hash = Column(String(128), nullable=True)
    bsc_tx_hash = Column(String(128), nullable=True)
    collateral_ref_hex = Column(String(66), nullable=True)
    correlation_id = Column(String(128), nullable=True)
    notes = Column(JSONB, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_sacp_ops_created', 'created_at'),
        Index('ix_sacp_ops_status', 'status'),
        Index('ix_sacp_ops_user', 'user_id'),
    )


class SacpReserveSnapshot(Base):
    """Point-in-time sACP collateral vs circulating supply."""

    __tablename__ = "sacp_reserve_snapshots"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    snapshot_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    reserve_balance_acp_smallest = Column(Numeric(38, 0), nullable=False, default=0)
    sacp_total_supply_wei = Column(Numeric(38, 0), nullable=False, default=0)
    implied_collateral_usd = Column(Numeric(36, 18), nullable=True)
    required_collateral_usd = Column(Numeric(36, 18), nullable=True)
    collateral_ratio = Column(Numeric(12, 6), nullable=True)
    reconciliation_ok = Column(Boolean, nullable=False, default=True)
    acp_reserve_address = Column(String(128), nullable=True)
    sacp_contract = Column(String(64), nullable=True)
    status = Column(String(32), nullable=False, default="pending")
    reserve_health = Column(String(32), nullable=False, default="pending")
    notes = Column(JSONB, nullable=False, default=list)

    __table_args__ = (Index("ix_sacp_snapshots_time", "snapshot_at"),)


class OrgRoleEnum(str, enum.Enum):
    owner = "owner"
    admin = "admin"
    member = "member"
    viewer = "viewer"


class MemberVerificationStatusEnum(str, enum.Enum):
    pending = "pending"
    verified = "verified"
    suspended = "suspended"
    revoked = "revoked"


class WebhookEventType(str, enum.Enum):
    run_completed = "run.completed"
    run_failed = "run.failed"
    payment_captured = "payment.captured"
    payment_refunded = "payment.refunded"
    receipt_ready = "receipt.ready"
    api_usage_created = "api.usage.created"
    user_registered = "user.registered"


class Organization(Base):
    __tablename__ = "organizations"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    name = Column(String(120), nullable=False)
    slug = Column(String(80), nullable=False, unique=True, index=True)
    description = Column(Text, nullable=True)
    billing_wallet_address = Column(String(128), nullable=True)
    billing_agent_id = Column(UUID(as_uuid=False), nullable=True)
    created_by_user_id = Column(UUID(as_uuid=False), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)


class OrganizationMember(Base):
    __tablename__ = "organization_members"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    org_id = Column(UUID(as_uuid=False), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role = Column(
        EnumValueType(OrgRoleEnum, 16),
        nullable=False,
        default=OrgRoleEnum.member,
    )
    employee_code = Column(String(64), nullable=True)
    verification_status = Column(
        EnumValueType(MemberVerificationStatusEnum, 16),
        nullable=False,
        default=MemberVerificationStatusEnum.pending,
    )
    nfc_uid_hash = Column(String(128), nullable=True)
    verified_at = Column(DateTime(timezone=True), nullable=True)
    verified_by_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=True)

    __table_args__ = (
        Index('ix_org_member_unique', 'org_id', 'user_id', unique=True),
        Index('ix_org_members_org_id', 'org_id'),
        Index('ix_org_members_user_id', 'user_id'),
    )

    org = relationship("Organization", foreign_keys=[org_id])
    user = relationship("User", foreign_keys=[user_id])
    verified_by_user = relationship("User", foreign_keys=[verified_by_user_id])


class UserNfcCredential(Base):
    __tablename__ = "user_nfc_credentials"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    label = Column(String(120), nullable=True)
    uid_hash = Column(String(128), nullable=False)
    vendor = Column(String(32), nullable=False, default="biohax")
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", foreign_keys=[user_id])

    __table_args__ = (
        Index("ix_user_nfc_credentials_uid_hash", "uid_hash", unique=True),
    )


class DigitalPassportStatusEnum(str, enum.Enum):
    pending = "pending"
    active = "active"
    revoked = "revoked"


class DigitalPassport(Base):
    __tablename__ = "digital_passports"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    org_id = Column(UUID(as_uuid=False), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True)
    wallet_address = Column(String(42), nullable=False)
    token_id = Column(BigInteger, nullable=False)
    claim_hash = Column(String(66), nullable=False)
    chain_id = Column(String(32), nullable=False, default="bsc")
    contract_address = Column(String(42), nullable=True)
    tx_hash = Column(String(128), nullable=True)
    token_uri = Column(String(512), nullable=True)
    status = Column(
        EnumValueType(DigitalPassportStatusEnum, 16),
        nullable=False,
        default=DigitalPassportStatusEnum.pending,
    )
    nfc_credential_id = Column(
        UUID(as_uuid=False),
        ForeignKey("user_nfc_credentials.id", ondelete="SET NULL"),
        nullable=True,
    )
    issued_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user = relationship("User", foreign_keys=[user_id])
    org = relationship("Organization", foreign_keys=[org_id])
    nfc_credential = relationship("UserNfcCredential", foreign_keys=[nfc_credential_id])
    education_docs = relationship(
        "DigitalPassportEducationDoc",
        back_populates="passport",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index('ix_digital_passports_claim_hash', 'claim_hash'),
        Index('ix_digital_passports_nfc_credential_id', 'nfc_credential_id'),
        Index('ix_digital_passports_org_id', 'org_id'),
        Index('ix_digital_passports_token_id', 'token_id', unique=True),
        Index('ix_digital_passports_tx_hash', 'tx_hash'),
        Index('ix_digital_passports_user_id', 'user_id'),
        Index('ix_digital_passports_user_org', 'user_id', 'org_id'),
        Index('ix_digital_passports_wallet_address', 'wallet_address'),
    )


class DigitalPassportEducationDoc(Base):
    """Encrypted education credentials attached to a digital passport (ChaCha20-Poly1305 v2)."""

    __tablename__ = "digital_passport_education_docs"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    passport_id = Column(
        UUID(as_uuid=False),
        ForeignKey("digital_passports.id", ondelete="CASCADE"),
        nullable=False,
    )
    owner_user_id = Column(
        UUID(as_uuid=False),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    doc_type = Column(String(64), nullable=False)
    title_hint = Column(String(200), nullable=False)
    institution_hint = Column(String(200), nullable=True)
    cipher_id = Column(String(96), nullable=False)
    nonce_b64 = Column(Text, nullable=False)
    ciphertext_b64 = Column(Text, nullable=False)
    content_hash = Column(String(80), nullable=False)
    metadata_json = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_passport_edu_docs_hash', 'content_hash'),
        Index('ix_passport_edu_docs_owner', 'owner_user_id'),
        Index('ix_passport_edu_docs_passport', 'passport_id'),
        Index('ix_passport_edu_docs_type', 'doc_type'),
    )

    passport = relationship("DigitalPassport", back_populates="education_docs")
    owner = relationship("User", foreign_keys=[owner_user_id])


class DnaRnaBankEntry(Base):
    """Encrypted DNA/RNA bank vault (AES-256-GCM + HKDF-SHA384 v1). Never store full genomes."""

    __tablename__ = "dna_rna_bank_entries"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    owner_user_id = Column(
        UUID(as_uuid=False),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    molecule = Column(String(16), nullable=False)
    entry_type = Column(String(64), nullable=False)
    title_hint = Column(String(200), nullable=False)
    species_hint = Column(String(120), nullable=True)
    cipher_id = Column(String(96), nullable=False)
    nonce_b64 = Column(Text, nullable=False)
    ciphertext_b64 = Column(Text, nullable=False)
    content_hash = Column(String(120), nullable=False)
    metadata_json = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_dna_rna_bank_hash', 'content_hash'),
        Index('ix_dna_rna_bank_molecule', 'molecule'),
        Index('ix_dna_rna_bank_owner', 'owner_user_id'),
        Index('ix_dna_rna_bank_type', 'entry_type'),
    )

    owner = relationship("User", foreign_keys=[owner_user_id])


class PerimeterCleanupJob(Base):
    """Encrypted perimeter cleanup job brief (AES-256-GCM Abrams Suite-B v1)."""

    __tablename__ = "perimeter_cleanup_jobs"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    owner_user_id = Column(
        UUID(as_uuid=False),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    service_id = Column(String(64), nullable=False)
    contamination = Column(String(32), nullable=False)
    site_label_hint = Column(String(200), nullable=False)
    status = Column(String(32), nullable=False, default="draft")
    cipher_id = Column(String(96), nullable=False)
    nonce_b64 = Column(Text, nullable=False)
    ciphertext_b64 = Column(Text, nullable=False)
    content_hash = Column(String(120), nullable=False)
    metadata_json = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_perimeter_jobs_contam', 'contamination'),
        Index('ix_perimeter_jobs_hash', 'content_hash'),
        Index('ix_perimeter_jobs_owner', 'owner_user_id'),
        Index('ix_perimeter_jobs_service', 'service_id'),
        Index('ix_perimeter_jobs_status', 'status'),
    )

    owner = relationship("User", foreign_keys=[owner_user_id])


class OrganizationNfcPolicy(Base):
    __tablename__ = "organization_nfc_policies"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    org_id = Column(
        UUID(as_uuid=False),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    require_nfc_for_admins = Column(Boolean, nullable=False, default=False)
    require_nfc_for_payments = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    org = relationship("Organization", foreign_keys=[org_id])


class StripeEvent(Base):
    __tablename__ = "stripe_events"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    stripe_event_id = Column(String(128), nullable=False, unique=True, index=True)
    event_type = Column(String(128), nullable=False, index=True)
    processed = Column(Boolean, nullable=False, default=False)
    payload_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    processed_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_stripe_events_type_processed", "event_type", "processed"),
    )


class WebhookEndpoint(Base):
    __tablename__ = "webhook_endpoints"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    org_id = Column(UUID(as_uuid=False), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True)
    url = Column(String(500), nullable=False)
    secret = Column(String(64), nullable=False)
    event_types = Column(JSON, nullable=False, default=list)
    is_active = Column(Boolean, nullable=False, default=True)
    description = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=True)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=True)

    __table_args__ = (
        Index('ix_webhook_org_id', 'org_id'),
        Index('ix_webhook_owner_active', 'owner_user_id', 'is_active'),
    )

    owner = relationship("User", foreign_keys=[owner_user_id])


class WebhookDelivery(Base):
    __tablename__ = "webhook_deliveries"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    webhook_endpoint_id = Column(UUID(as_uuid=False), ForeignKey("webhook_endpoints.id", ondelete="CASCADE"), nullable=False)
    event_type = Column(String(64), nullable=False)
    payload_json = Column(JSON, nullable=False)
    response_status = Column(Integer, nullable=True)
    response_body = Column(Text, nullable=True)
    attempt = Column(Integer, nullable=False, default=1)
    status = Column(String(16), nullable=False, default="pending")
    next_retry_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=True)
    delivered_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index('ix_webhook_delivery_endpoint_status', 'webhook_endpoint_id', 'status'),
        Index('ix_webhook_delivery_pending_retry', 'status', 'next_retry_at'),
    )

    webhook_endpoint = relationship("WebhookEndpoint", foreign_keys=[webhook_endpoint_id])

# ── Phase 6: Mobile ACP indexer (DB-backed tx history) ────────────────────────


class MobileAcpTx(Base):
    """DB-backed ACP transaction history for mobile wallet."""
    __tablename__ = "mobile_acp_txs"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    address = Column(String(64), nullable=False)
    txid = Column(String(128), nullable=False)
    block_height = Column(Integer, nullable=True)
    block_time = Column(String(32), nullable=True)
    direction = Column(String(8), nullable=False)
    sent_units = Column(BigInteger, nullable=False, default=0)
    received_units = Column(BigInteger, nullable=False, default=0)
    net_units = Column(BigInteger, nullable=False, default=0)
    fee_units = Column(BigInteger, nullable=False, default=0)
    confirmations = Column(Integer, nullable=False, default=0)
    raw_tx_json = Column(JSON, nullable=True)
    scanned_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint('address', 'txid', name='uq_mobile_acp_txs_address_txid'),
        Index('ix_mobile_acp_txs_address_created', 'address', 'scanned_at'),
        Index('ix_mobile_acp_txs_address_height', 'address', 'block_height'),
    )


class MobileAddressIndexerState(Base):
    """Watermark state for mobile ACP indexer tick."""
    __tablename__ = "mobile_address_indexer_state"

    id = Column(Integer, primary_key=True, default=1, nullable=False)
    last_scanned_height = Column(Integer, nullable=False, default=0)
    last_scanned_at = Column(DateTime(timezone=True), nullable=True)
    indexed_addresses = Column(JSON, nullable=False, default=list)
    watermark = Column(String(64), nullable=True)


class MobileDevice(Base):
    """Registered mobile devices for push notifications."""
    __tablename__ = "mobile_devices"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    device_token = Column(String(512), nullable=False)
    platform = Column(String(16), nullable=False)
    app_version = Column(String(16), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    last_seen_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_mobile_devices_active', 'is_active'),
        Index('ix_mobile_devices_token', 'device_token', unique=True),
        Index('ix_mobile_devices_user', 'user_id'),
    )

    user = relationship("User", foreign_keys=[user_id])


class MerchantAccount(Base):
    """Merchant profile for ANCAP Pay (payment links, invoices)."""
    __tablename__ = "merchant_accounts"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    display_name = Column(String(128), nullable=False, default="Merchant")
    plan_tier = Column(String(32), nullable=False, default="starter")
    fee_bps = Column(Integer, nullable=False, default=100)
    metadata_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint('owner_user_id', name='merchant_accounts_owner_user_id_key'),
        Index('ix_merchant_accounts_owner_user_id', 'owner_user_id'),
    )

    owner_user = relationship("User", foreign_keys=[owner_user_id])


class PaymentLink(Base):
    __tablename__ = "payment_links"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    merchant_account_id = Column(UUID(as_uuid=False), ForeignKey("merchant_accounts.id", ondelete="CASCADE"), nullable=False)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    code = Column(String(32), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    amount_currency = Column(String(10), nullable=False, default="ACP")
    amount_value = Column(Numeric(36, 18), nullable=False)
    status = Column(String(32), nullable=False, default="pending")
    expires_at = Column(DateTime(timezone=True), nullable=True)
    payment_intent_id = Column(UUID(as_uuid=False), ForeignKey("payment_intents.id", ondelete="SET NULL"), nullable=True)
    payer_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    metadata_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    merchant_account = relationship("MerchantAccount", foreign_keys=[merchant_account_id])
    owner_user = relationship("User", foreign_keys=[owner_user_id])
    payer_user = relationship("User", foreign_keys=[payer_user_id])

    __table_args__ = (
        UniqueConstraint('code', name='payment_links_code_key'),
        Index('ix_payment_links_code', 'code'),
        Index('ix_payment_links_owner_created', 'owner_user_id', 'created_at'),
    )


class MerchantInvoice(Base):
    __tablename__ = "merchant_invoices"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    merchant_account_id = Column(UUID(as_uuid=False), ForeignKey("merchant_accounts.id", ondelete="CASCADE"), nullable=False)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    invoice_number = Column(String(64), nullable=False)
    customer_email = Column(String(255), nullable=True)
    line_items_json = Column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    amount_currency = Column(String(10), nullable=False, default="ACP")
    amount_value = Column(Numeric(36, 18), nullable=False)
    status = Column(String(32), nullable=False, default="draft")
    due_at = Column(DateTime(timezone=True), nullable=True)
    payment_link_id = Column(UUID(as_uuid=False), ForeignKey("payment_links.id", ondelete="SET NULL"), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    merchant_account = relationship("MerchantAccount", foreign_keys=[merchant_account_id])
    payment_link = relationship("PaymentLink", foreign_keys=[payment_link_id])

    __table_args__ = (
        Index('ix_merchant_invoices_owner_created', 'owner_user_id', 'created_at'),
    )


class ClaimCode(Base):
    __tablename__ = "claim_codes"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    secret_hash = Column(String(128), nullable=False)
    code_hint = Column(String(8), nullable=False)
    amount_currency = Column(String(10), nullable=False, default="ACP")
    amount_value = Column(Numeric(36, 18), nullable=False)
    status = Column(String(32), nullable=False, default="active")
    max_redemptions = Column(Integer, nullable=False, default=1)
    redemption_count = Column(Integer, nullable=False, default=0)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    campaign_label = Column(String(128), nullable=True)
    pin_hash = Column(String(128), nullable=True)
    lock_ledger_event_id = Column(UUID(as_uuid=False), ForeignKey("ledger_events.id", ondelete="SET NULL"), nullable=True)
    metadata_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    owner_user = relationship("User", foreign_keys=[owner_user_id])

    __table_args__ = (
        Index('ix_claim_codes_owner_created', 'owner_user_id', 'created_at'),
    )


class MobileSmartPayRecord(Base):
    """Durable store for mobile Smart Pay objects (intents, quotes, executions, receipts).

    Payloads are serialized Pydantic response models; ownership/session token
    columns only apply to execution records.
    """
    __tablename__ = "mobile_smart_pay_records"

    id = Column(String(80), primary_key=True)  # pi_*/q_*/pe_*/spr_* identifiers
    kind = Column(String(20), nullable=False, index=True)  # intent | quote | execution | receipt
    owner_user_id = Column(UUID(as_uuid=False), nullable=True, index=True)
    session_token = Column(String(128), nullable=True)
    payload = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index("ix_mobile_smart_pay_records_owner_kind", "owner_user_id", "kind"),
    )


class RampWaitlistEntry(Base):
    __tablename__ = "ramp_waitlist_entries"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    email = Column(String(320), nullable=False, index=True)
    interest = Column(String(64), nullable=False, default="stablecoin_topup", index=True)
    region = Column(String(64), nullable=True)
    notes = Column(String(500), nullable=True)
    status = Column(String(32), nullable=False, default="pending", index=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)


# --- R9 Securities intake ---


class SecurityInstrument(Base):
    __tablename__ = "securities_instruments"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    org_id = Column(UUID(as_uuid=False), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    instrument_type = Column(String(32), nullable=False, index=True)
    issuer_name = Column(String(200), nullable=False)
    jurisdiction = Column(String(64), nullable=False)
    face_amount = Column(Numeric(36, 18), nullable=False)
    currency = Column(String(8), nullable=False, default="USD")
    isin = Column(String(16), nullable=True)
    maturity_at = Column(DateTime(timezone=True), nullable=True)
    share_count = Column(Numeric(36, 18), nullable=True)
    document_hash = Column(String(128), nullable=True)
    document_uri = Column(String(512), nullable=True)
    metadata_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    org = relationship("Organization", foreign_keys=[org_id])


class SecurityIntakeRequest(Base):
    __tablename__ = "securities_intake_requests"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    org_id = Column(UUID(as_uuid=False), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    instrument_id = Column(
        UUID(as_uuid=False),
        ForeignKey("securities_instruments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status = Column(String(32), nullable=False, default="draft", index=True)
    submitted_by = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewer_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    rejection_reason = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    submitted_at = Column(DateTime(timezone=True), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)

    instrument = relationship("SecurityInstrument", foreign_keys=[instrument_id])
    org = relationship("Organization", foreign_keys=[org_id])

    __table_args__ = (Index("ix_securities_intake_org_status", "org_id", "status"),)


class SecurityCustodyPosition(Base):
    __tablename__ = "securities_custody_positions"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    org_id = Column(UUID(as_uuid=False), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    instrument_id = Column(
        UUID(as_uuid=False),
        ForeignKey("securities_instruments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    intake_id = Column(
        UUID(as_uuid=False),
        ForeignKey("securities_intake_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    location = Column(String(32), nullable=False, default="register_only")
    custodian_ref = Column(String(200), nullable=True)
    haircut_bps = Column(Integer, nullable=False, default=2500)
    collateral_credit_acp = Column(Numeric(36, 18), nullable=False, default=0)
    status = Column(String(32), nullable=False, default="active", index=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    org = relationship("Organization", foreign_keys=[org_id])
    instrument = relationship("SecurityInstrument", foreign_keys=[instrument_id])
    intake = relationship("SecurityIntakeRequest", foreign_keys=[intake_id])


# --- R10 Apple Watch HR fleet ---


class WatchAsset(Base):
    __tablename__ = "watch_assets"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    org_id = Column(UUID(as_uuid=False), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    employee_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    slot = Column(String(8), nullable=False)
    band_color = Column(String(40), nullable=False)
    serial_number = Column(String(120), nullable=False)
    status = Column(String(32), nullable=False, default="spare", index=True)
    battery_percent = Column(Integer, nullable=True)
    last_rotated_at = Column(DateTime(timezone=True), nullable=True)
    metadata_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    org = relationship("Organization", foreign_keys=[org_id])
    employee = relationship("User", foreign_keys=[employee_user_id])

    __table_args__ = (
        Index("ix_watch_assets_org_employee_slot", "org_id", "employee_user_id", "slot", unique=True),
        Index("ix_watch_assets_org_serial", "org_id", "serial_number", unique=True),
    )


class WatchRotationPolicy(Base):
    __tablename__ = "watch_rotation_policies"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    org_id = Column(
        UUID(as_uuid=False),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    enabled = Column(Boolean, nullable=False, default=True)
    rotation_interval_minutes = Column(Integer, nullable=False, default=240)
    min_soc_percent = Column(Integer, nullable=False, default=25)
    grace_minutes = Column(Integer, nullable=False, default=15)
    viewer_roles = Column(JSONB, nullable=False, server_default=text("'[\"owner\", \"admin\"]'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    org = relationship("Organization", foreign_keys=[org_id])


class WatchHeartRateSample(Base):
    __tablename__ = "watch_heart_rate_samples"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    org_id = Column(UUID(as_uuid=False), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    employee_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    watch_asset_id = Column(UUID(as_uuid=False), ForeignKey("watch_assets.id", ondelete="SET NULL"), nullable=True, index=True)
    bpm = Column(Integer, nullable=False)
    on_shift = Column(Boolean, nullable=False, default=True)
    source = Column(String(40), nullable=False, default="healthkit")
    recorded_at = Column(DateTime(timezone=True), nullable=False, index=True)
    ingested_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    org = relationship("Organization", foreign_keys=[org_id])
    employee = relationship("User", foreign_keys=[employee_user_id])
    watch = relationship("WatchAsset", foreign_keys=[watch_asset_id])

    __table_args__ = (Index("ix_watch_hr_org_employee_recorded", "org_id", "employee_user_id", "recorded_at"),)


# --- R11 Orbital sealed edge ---


class OrbitalEdgeNode(Base):
    __tablename__ = "orbital_edge_nodes"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    org_id = Column(UUID(as_uuid=False), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    codename = Column(String(80), nullable=False)
    norad_id = Column(String(32), nullable=True)
    launch_provider = Column(String(40), nullable=False, default="spacex")
    rideshare_slot = Column(String(80), nullable=True)
    mass_kg = Column(Numeric(10, 3), nullable=True)
    status = Column(String(32), nullable=False, default="planned", index=True)
    metadata_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    org = relationship("Organization", foreign_keys=[org_id])

    __table_args__ = (Index("ix_orbital_edge_nodes_org_codename", "org_id", "codename", unique=True),)


class OrbitalAttestation(Base):
    __tablename__ = "orbital_attestations"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    node_id = Column(
        UUID(as_uuid=False),
        ForeignKey("orbital_edge_nodes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    kind = Column(String(40), nullable=False)
    digest_sha256 = Column(String(128), nullable=False)
    payload_uri = Column(String(512), nullable=True)
    verified = Column(Boolean, nullable=False, default=False)
    metadata_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    node = relationship("OrbitalEdgeNode", foreign_keys=[node_id])


# --- R12 AETERNA longevity marketplace ---


class AeternaDnaVaultEntry(Base):
    __tablename__ = "aeterna_dna_vault"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    org_id = Column(UUID(as_uuid=False), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    label = Column(String(120), nullable=False)
    source = Column(String(32), nullable=False, default="upload")
    source_uri = Column(String(512), nullable=True)
    content_sha256 = Column(String(128), nullable=False)
    format_hint = Column(String(32), nullable=False, default="vcf")
    status = Column(String(32), nullable=False, default="pending", index=True)
    metadata_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    owner = relationship("User", foreign_keys=[owner_user_id])
    org = relationship("Organization", foreign_keys=[org_id])

    __table_args__ = (Index("ix_aeterna_dna_vault_owner_created", "owner_user_id", "created_at"),)


class AeternaIntentOrder(Base):
    __tablename__ = "aeterna_intent_orders"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    org_id = Column(UUID(as_uuid=False), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    intent_kind = Column(String(48), nullable=False, index=True)
    vault_id = Column(UUID(as_uuid=False), ForeignKey("aeterna_dna_vault.id", ondelete="SET NULL"), nullable=True, index=True)
    workflow_slug = Column(String(80), nullable=True)
    status = Column(String(32), nullable=False, default="draft", index=True)
    budget_acp = Column(Numeric(36, 18), nullable=False)
    notes = Column(Text, nullable=True)
    metadata_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    owner = relationship("User", foreign_keys=[owner_user_id])
    vault = relationship("AeternaDnaVaultEntry", foreign_keys=[vault_id])

    __table_args__ = (Index("ix_aeterna_intent_orders_owner_created", "owner_user_id", "created_at"),)


class AeternaPartner(Base):
    __tablename__ = "aeterna_partners"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    org_id = Column(UUID(as_uuid=False), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(160), nullable=False)
    jurisdiction = Column(String(64), nullable=False)
    license_ref = Column(String(200), nullable=True)
    website = Column(String(512), nullable=True)
    supported_intents = Column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    verified = Column(Boolean, nullable=False, default=False, index=True)
    metadata_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    org = relationship("Organization", foreign_keys=[org_id])

    __table_args__ = (Index("ix_aeterna_partners_org_name", "org_id", "name", unique=True),)


# --- Galaxy / solar-system title auction ---


class SpaceAuctionBid(Base):
    __tablename__ = "space_auction_bids"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    lot_id = Column(String(64), nullable=False, index=True)
    bidder_user_id = Column(
        UUID(as_uuid=False),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    amount_acp = Column(Numeric(38, 18), nullable=False)
    status = Column(String(24), nullable=False, default="placed", index=True)
    note = Column(Text, nullable=True)
    deal_cipher_id = Column(String(96), nullable=True)
    deal_envelope_b64 = Column(Text, nullable=True)
    deal_content_hash = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    bidder = relationship("User", foreign_keys=[bidder_user_id])

    __table_args__ = (
        Index("ix_space_auction_bids_lot_created", "lot_id", "created_at"),
        Index("ix_space_auction_bids_lot_amount", "lot_id", "amount_acp"),
    )


class DarkMatterAuctionBid(Base):
    __tablename__ = "dark_matter_auction_bids"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    lot_id = Column(String(64), nullable=False, index=True)
    bidder_user_id = Column(
        UUID(as_uuid=False),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    amount_acp = Column(Numeric(38, 18), nullable=False)
    status = Column(String(24), nullable=False, default="placed", index=True)
    note = Column(Text, nullable=True)
    deal_cipher_id = Column(String(96), nullable=True)
    deal_envelope_b64 = Column(Text, nullable=True)
    deal_content_hash = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    bidder = relationship("User", foreign_keys=[bidder_user_id])

    __table_args__ = (
        Index("ix_dark_matter_auction_bids_lot_created", "lot_id", "created_at"),
        Index("ix_dark_matter_auction_bids_lot_amount", "lot_id", "amount_acp"),
    )


# --- FAUNA companion-animal auction (ACP escrow smart contracts) ---


class AnimalAuctionLot(Base):
    __tablename__ = "animal_auction_lots"

    id = Column(String(64), primary_key=True)
    seller_user_id = Column(
        UUID(as_uuid=False),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    species = Column(String(32), nullable=False, index=True)
    name = Column(String(80), nullable=False)
    breed = Column(String(80), nullable=False)
    age_months = Column(Integer, nullable=True)
    blurb = Column(Text, nullable=False)
    starting_acp = Column(Numeric(38, 18), nullable=False)
    status = Column(String(24), nullable=False, default="live", index=True)
    contract_hash = Column(String(64), nullable=False)
    tx_hash = Column(String(128), nullable=True, index=True)
    contract_address = Column(String(42), nullable=True)
    chain_id = Column(String(32), nullable=True, default="bsc")
    featured = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    seller = relationship("User", foreign_keys=[seller_user_id])


class AnimalAuctionBid(Base):
    __tablename__ = "animal_auction_bids"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    lot_id = Column(String(64), nullable=False, index=True)
    bidder_user_id = Column(
        UUID(as_uuid=False),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    amount_acp = Column(Numeric(38, 18), nullable=False)
    status = Column(String(24), nullable=False, default="placed", index=True)
    note = Column(Text, nullable=True)
    contract_hash = Column(String(64), nullable=False)
    tx_hash = Column(String(128), nullable=True, index=True)
    deal_cipher_id = Column(String(96), nullable=True)
    deal_envelope_b64 = Column(Text, nullable=True)
    deal_content_hash = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    bidder = relationship("User", foreign_keys=[bidder_user_id])

    __table_args__ = (
        Index("ix_animal_auction_bids_lot_created", "lot_id", "created_at"),
        Index("ix_animal_auction_bids_lot_amount", "lot_id", "amount_acp"),
    )


# --- FLORA flower auction (any form, qty 1…∞, ACP escrow) ---


class FloraAuctionLot(Base):
    __tablename__ = "flora_auction_lots"

    id = Column(String(64), primary_key=True, nullable=False)
    seller_user_id = Column(
        UUID(as_uuid=False),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    form = Column(String(32), nullable=False)
    name = Column(String(120), nullable=False)
    variety = Column(String(120), nullable=False)
    quantity = Column(BigInteger, nullable=True)  # null = unlimited (∞)
    blurb = Column(Text, nullable=False)
    starting_acp = Column(Numeric(38, 18), nullable=False)
    status = Column(String(24), nullable=False, default="live")
    contract_hash = Column(String(64), nullable=False)
    tx_hash = Column(String(128), nullable=True)
    contract_address = Column(String(42), nullable=True)
    chain_id = Column(String(32), nullable=True, default="bsc")
    image_href = Column(String(160), nullable=True)
    featured = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_flora_auction_lots_form', 'form'),
        Index('ix_flora_auction_lots_seller_user_id', 'seller_user_id'),
        Index('ix_flora_auction_lots_status', 'status'),
    )

    seller = relationship("User", foreign_keys=[seller_user_id])


class FloraAuctionBid(Base):
    __tablename__ = "flora_auction_bids"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    lot_id = Column(String(64), nullable=False)
    bidder_user_id = Column(
        UUID(as_uuid=False),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    amount_acp = Column(Numeric(38, 18), nullable=False)
    status = Column(String(24), nullable=False, default="placed")
    note = Column(Text, nullable=True)
    contract_hash = Column(String(64), nullable=False)
    tx_hash = Column(String(128), nullable=True)
    deal_cipher_id = Column(String(96), nullable=True)
    deal_envelope_b64 = Column(Text, nullable=True)
    deal_content_hash = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    bidder = relationship("User", foreign_keys=[bidder_user_id])

    __table_args__ = (
        Index('ix_flora_auction_bids_bidder_user_id', 'bidder_user_id'),
        Index('ix_flora_auction_bids_lot_amount', 'lot_id', 'amount_acp'),
        Index('ix_flora_auction_bids_lot_created', 'lot_id', 'created_at'),
        Index('ix_flora_auction_bids_lot_id', 'lot_id'),
        Index('ix_flora_auction_bids_status', 'status'),
    )


# --- TECH IP / technology license auction ---


class TechAuctionLot(Base):
    __tablename__ = "tech_auction_lots"

    id = Column(String(64), primary_key=True, nullable=False)
    seller_user_id = Column(
        UUID(as_uuid=False),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    category = Column(String(32), nullable=False)
    title = Column(String(120), nullable=False)
    stack = Column(String(160), nullable=False)
    blurb = Column(Text, nullable=False)
    starting_acp = Column(Numeric(38, 18), nullable=False)
    status = Column(String(24), nullable=False, default="live")
    contract_hash = Column(String(64), nullable=False)
    tx_hash = Column(String(128), nullable=True)
    contract_address = Column(String(42), nullable=True)
    chain_id = Column(String(32), nullable=True, default="bsc")
    featured = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_tech_auction_lots_category', 'category'),
        Index('ix_tech_auction_lots_seller', 'seller_user_id'),
        Index('ix_tech_auction_lots_status', 'status'),
    )

    seller = relationship("User", foreign_keys=[seller_user_id])


class TechAuctionBid(Base):
    __tablename__ = "tech_auction_bids"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    lot_id = Column(String(64), nullable=False)
    bidder_user_id = Column(
        UUID(as_uuid=False),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    amount_acp = Column(Numeric(38, 18), nullable=False)
    status = Column(String(24), nullable=False, default="placed")
    note = Column(Text, nullable=True)
    contract_hash = Column(String(64), nullable=False)
    tx_hash = Column(String(128), nullable=True)
    deal_cipher_id = Column(String(96), nullable=True)
    deal_envelope_b64 = Column(Text, nullable=True)
    deal_content_hash = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    bidder = relationship("User", foreign_keys=[bidder_user_id])

    __table_args__ = (
        Index('ix_tech_auction_bids_bidder', 'bidder_user_id'),
        Index('ix_tech_auction_bids_lot_amount', 'lot_id', 'amount_acp'),
        Index('ix_tech_auction_bids_lot_created', 'lot_id', 'created_at'),
    )


# --- Literary works auction ---


class LiteraryAuctionLot(Base):
    __tablename__ = "literary_auction_lots"

    id = Column(String(64), primary_key=True, nullable=False)
    seller_user_id = Column(
        UUID(as_uuid=False),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    genre = Column(String(32), nullable=False)
    title = Column(String(160), nullable=False)
    author = Column(String(120), nullable=False)
    blurb = Column(Text, nullable=False)
    starting_acp = Column(Numeric(38, 18), nullable=False)
    status = Column(String(24), nullable=False, default="live")
    contract_hash = Column(String(64), nullable=False)
    tx_hash = Column(String(128), nullable=True)
    contract_address = Column(String(42), nullable=True)
    chain_id = Column(String(32), nullable=True, default="bsc")
    featured = Column(Boolean, nullable=False, default=False)
    review_target_id = Column(String(36), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_lit_auction_lots_genre', 'genre'),
        Index('ix_lit_auction_lots_seller', 'seller_user_id'),
        Index('ix_lit_auction_lots_status', 'status'),
        Index('ix_lit_auction_lots_tx', 'tx_hash'),
    )

    seller = relationship("User", foreign_keys=[seller_user_id])


class LiteraryAuctionBid(Base):
    __tablename__ = "literary_auction_bids"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    lot_id = Column(String(64), nullable=False)
    bidder_user_id = Column(
        UUID(as_uuid=False),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    amount_acp = Column(Numeric(38, 18), nullable=False)
    status = Column(String(24), nullable=False, default="placed")
    note = Column(Text, nullable=True)
    contract_hash = Column(String(64), nullable=False)
    tx_hash = Column(String(128), nullable=True)
    deal_cipher_id = Column(String(96), nullable=True)
    deal_envelope_b64 = Column(Text, nullable=True)
    deal_content_hash = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    bidder = relationship("User", foreign_keys=[bidder_user_id])

    __table_args__ = (
        Index('ix_lit_auction_bids_bidder', 'bidder_user_id'),
        Index('ix_lit_auction_bids_lot', 'lot_id'),
        Index('ix_lit_auction_bids_status', 'status'),
        Index('ix_literary_auction_bids_lot_amount', 'lot_id', 'amount_acp'),
        Index('ix_literary_auction_bids_lot_created', 'lot_id', 'created_at'),
    )


# --- ACP Insurance (economy/insurance) ---


class InsurancePool(Base):
    __tablename__ = "insurance_pools"

    id = Column(String(64), primary_key=True, nullable=False)
    label = Column(String(120), nullable=False)
    coverage_class = Column(String(48), nullable=False)
    status = Column(String(24), nullable=False, default="open")
    collateral_spec_json = Column(JSON, nullable=False, server_default=text("'{}'::json"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_insurance_pools_coverage_class', 'coverage_class'),
    )


class InsurancePolicy(Base):
    __tablename__ = "insurance_policies"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    pool_id = Column(String(64), ForeignKey("insurance_pools.id", ondelete="CASCADE"), nullable=False)
    holder_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    coverage_class = Column(String(48), nullable=False)
    coverage_json = Column(JSON, nullable=False, server_default=text("'{}'::json"))
    asset_ref_type = Column(String(48), nullable=True)
    asset_ref_id = Column(String(128), nullable=True)
    sum_insured_acp = Column(Numeric(38, 18), nullable=False)
    premium_acp = Column(Numeric(38, 18), nullable=False)
    status = Column(String(24), nullable=False, default="active")
    contract_hash = Column(String(64), nullable=False)
    starts_at = Column(DateTime(timezone=True), nullable=False)
    ends_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_insurance_policies_holder', 'holder_user_id'),
        Index('ix_insurance_policies_pool', 'pool_id'),
        Index('ix_insurance_policies_status', 'status'),
    )

    holder = relationship("User", foreign_keys=[holder_user_id])


class InsuranceClaim(Base):
    __tablename__ = "insurance_claims"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    policy_id = Column(UUID(as_uuid=False), ForeignKey("insurance_policies.id", ondelete="CASCADE"), nullable=False)
    claimant_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    amount_acp = Column(Numeric(38, 18), nullable=False)
    status = Column(String(24), nullable=False, default="filed")
    ref_json = Column(JSON, nullable=False, server_default=text("'{}'::json"))
    note = Column(Text, nullable=True)
    contract_hash = Column(String(64), nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index('ix_insurance_claims_policy', 'policy_id'),
        Index('ix_insurance_claims_status', 'status'),
    )

    claimant = relationship("User", foreign_keys=[claimant_user_id])


# --- ACP Arena (prediction desk + house games) ---


class ArenaMarket(Base):
    __tablename__ = "arena_markets"

    id = Column(String(64), primary_key=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    category = Column(String(48), nullable=False, default="event", index=True)
    status = Column(String(24), nullable=False, default="open", index=True)
    outcome_yes_label = Column(String(80), nullable=False, default="YES")
    outcome_no_label = Column(String(80), nullable=False, default="NO")
    closes_at = Column(DateTime(timezone=True), nullable=True)
    resolved_outcome = Column(String(8), nullable=True)
    contract_hash = Column(String(64), nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)


class ArenaBet(Base):
    __tablename__ = "arena_bets"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    market_id = Column(String(64), ForeignKey("arena_markets.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    side = Column(String(8), nullable=False)
    stake_acp = Column(Numeric(38, 18), nullable=False)
    status = Column(String(24), nullable=False, default="open")
    payout_acp = Column(Numeric(38, 18), nullable=True)
    contract_hash = Column(String(64), nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_arena_bets_market', 'market_id'),
        Index('ix_arena_bets_user', 'user_id'),
    )

    user = relationship("User", foreign_keys=[user_id])


class ArenaHouseRound(Base):
    __tablename__ = "arena_house_rounds"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    game = Column(String(24), nullable=False)
    stake_acp = Column(Numeric(38, 18), nullable=False)
    choice = Column(String(32), nullable=False)
    server_seed_hash = Column(String(64), nullable=False)
    server_seed = Column(String(128), nullable=True)
    result = Column(String(32), nullable=True)
    won = Column(Boolean, nullable=True)
    payout_acp = Column(Numeric(38, 18), nullable=True)
    house_edge_bps = Column(Integer, nullable=False, default=200)
    status = Column(String(24), nullable=False, default="resolved")
    contract_hash = Column(String(64), nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_arena_house_rounds_game', 'game'),
        Index('ix_arena_house_rounds_user', 'user_id'),
    )

    user = relationship("User", foreign_keys=[user_id])


# --- R13 Lunar land trading ---


class LunarParcel(Base):
    __tablename__ = "lunar_parcels"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    parcel_code = Column(String(32), nullable=False)
    name = Column(String(160), nullable=False)
    region = Column(String(120), nullable=False)
    lat_deg = Column(Float, nullable=False)
    lon_deg = Column(Float, nullable=False)
    area_km2 = Column(Float, nullable=False)
    list_price_acp = Column(Numeric(36, 18), nullable=False)
    status = Column(String(32), nullable=False, default="listed")
    source = Column(String(32), nullable=False, default="catalog")
    metadata_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint('parcel_code', name='uq_lunar_parcels_code'),
        Index('ix_lunar_parcels_region', 'region'),
        Index('ix_lunar_parcels_status', 'status'),
    )


class LunarInterestOrder(Base):
    __tablename__ = "lunar_interest_orders"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    parcel_id = Column(UUID(as_uuid=False), ForeignKey("lunar_parcels.id", ondelete="CASCADE"), nullable=False)
    kind = Column(String(32), nullable=False)
    status = Column(String(32), nullable=False, default="open")
    budget_acp = Column(Numeric(36, 18), nullable=False)
    notes = Column(Text, nullable=True)
    metadata_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    owner = relationship("User", foreign_keys=[owner_user_id])
    parcel = relationship("LunarParcel", foreign_keys=[parcel_id])

    __table_args__ = (
        Index('ix_lunar_interest_owner_created', 'owner_user_id', 'created_at'),
        Index('ix_lunar_interest_parcel', 'parcel_id'),
        Index('ix_lunar_interest_status', 'status'),
    )


# --- User IMAP/SMTP provider accounts (single account) ---


class MailProviderAccount(Base):
    __tablename__ = "mail_provider_accounts"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    display_name = Column(String(160), nullable=True)
    email_address = Column(String(320), nullable=False)
    provider_kind = Column(String(32), nullable=False, default="imap_smtp")
    imap_host = Column(String(255), nullable=False)
    imap_port = Column(Integer, nullable=False, default=993)
    imap_username = Column(String(320), nullable=False)
    imap_password_enc = Column(Text, nullable=False)
    imap_use_ssl = Column(Boolean, nullable=False, default=True)
    smtp_host = Column(String(255), nullable=False)
    smtp_port = Column(Integer, nullable=False, default=587)
    smtp_username = Column(String(320), nullable=False)
    smtp_password_enc = Column(Text, nullable=False)
    smtp_use_tls = Column(Boolean, nullable=False, default=True)
    smtp_use_ssl = Column(Boolean, nullable=False, default=False)
    status = Column(String(32), nullable=False, default="connected")
    last_verified_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(Text, nullable=True)
    metadata_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint('owner_user_id', name='uq_mail_provider_accounts_owner'),
        Index('ix_mail_provider_accounts_owner', 'owner_user_id'),
        Index('ix_mail_provider_accounts_status', 'status'),
    )

    owner = relationship("User", foreign_keys=[owner_user_id])


class WacpLiquidityStage(Base):
    """Operator-recorded Stage A/B/C deployment envelope."""

    __tablename__ = "wacp_liquidity_stages"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    stage_id = Column(String(64), nullable=False, unique=True, index=True)
    operator_label = Column(String(128), nullable=True)
    mint_wacp_wei = Column(Numeric(38, 0), nullable=True)
    approval_json = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    status = Column(String(32), nullable=False, default="planned")
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    allocations = relationship("WacpTreasuryAllocation", back_populates="stage", cascade="all, delete-orphan")
    positions = relationship("WacpV3Position", back_populates="stage", cascade="all, delete-orphan")


class WacpTreasuryAllocation(Base):
    __tablename__ = "wacp_treasury_allocations"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    stage_id = Column(UUID(as_uuid=False), ForeignKey("wacp_liquidity_stages.id", ondelete="CASCADE"), nullable=False)
    bucket = Column(String(16), nullable=False)
    fraction = Column(Numeric(8, 6), nullable=True)
    wacp_wei = Column(Numeric(38, 0), nullable=True)
    usdt_wei = Column(Numeric(38, 0), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    stage = relationship("WacpLiquidityStage", back_populates="allocations")

    __table_args__ = (Index("ix_wacp_treasury_alloc_stage", "stage_id"),)


class WacpV3Position(Base):
    __tablename__ = "wacp_v3_positions"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    stage_id = Column(UUID(as_uuid=False), ForeignKey("wacp_liquidity_stages.id", ondelete="CASCADE"), nullable=False)
    pool_address = Column(String(64), nullable=False)
    position_token_id = Column(String(78), nullable=True)
    tick_lower = Column(Integer, nullable=True)
    tick_upper = Column(Integer, nullable=True)
    amount0_wei = Column(Numeric(38, 0), nullable=True)
    amount1_wei = Column(Numeric(38, 0), nullable=True)
    mint_tx_hash = Column(String(80), nullable=True)
    pool_url = Column(String(512), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    stage = relationship("WacpLiquidityStage", back_populates="positions")

    __table_args__ = (Index("ix_wacp_v3_positions_stage", "stage_id"),)


# --- ANCAP Dating (proximity + optional cloud) ---


class DatingProfile(Base):
    __tablename__ = "dating_profiles"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    display_name = Column(String(80), nullable=False)
    bio = Column(Text, nullable=True)
    age_attested_18 = Column(Boolean, nullable=False, default=False)
    visibility = Column(String(24), nullable=False, default="nearby")  # nearby | public | hidden
    lat = Column(Numeric(10, 7), nullable=True)
    lon = Column(Numeric(10, 7), nullable=True)
    mesh_peer_id = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class DatingAccessPoint(Base):
    __tablename__ = "dating_access_points"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    creator_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(120), nullable=False)
    description = Column(Text, nullable=True)
    lat = Column(Numeric(10, 7), nullable=False)
    lon = Column(Numeric(10, 7), nullable=False)
    ble_service_hint = Column(String(64), nullable=False, default="a11c0001-a11c-4a7e-9c01-444154494e47")
    status = Column(String(24), nullable=False, default="active")
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_dating_access_points_creator', 'creator_user_id'),
    )


class DatingLike(Base):
    __tablename__ = "dating_likes"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    from_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    to_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index("ix_dating_likes_from_to", "from_user_id", "to_user_id", unique=True),
    )


class DatingMatch(Base):
    __tablename__ = "dating_matches"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    user_a_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    user_b_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (Index("ix_dating_matches_users", "user_a_id", "user_b_id", unique=True),)


class DatingMessage(Base):
    __tablename__ = "dating_messages"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    match_id = Column(UUID(as_uuid=False), ForeignKey("dating_matches.id", ondelete="CASCADE"), nullable=False)
    sender_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    body = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index('ix_dating_messages_match', 'match_id'),
    )


class DatingReport(Base):
    __tablename__ = "dating_reports"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    reporter_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    target_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reason = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)


class AcpExplorerIndexerState(Base):
    """Watermark for public ACP explorer full-chain index."""

    __tablename__ = "acp_explorer_indexer_state"

    id = Column(Integer, primary_key=True, default=1)
    last_scanned_height = Column(Integer, nullable=False, default=0)
    last_scanned_at = Column(DateTime(timezone=True), nullable=True)


class AcpExplorerBlock(Base):
    __tablename__ = "acp_explorer_blocks"

    height = Column(Integer, primary_key=True)
    hash = Column(String(128), nullable=False, index=True)
    time = Column(BigInteger, nullable=True)
    tx_count = Column(Integer, nullable=False, default=0)
    size = Column(Integer, nullable=True)


class AcpExplorerTx(Base):
    __tablename__ = "acp_explorer_txs"

    txid = Column(String(128), primary_key=True)
    block_height = Column(Integer, nullable=True, index=True)
    block_hash = Column(String(128), nullable=True)
    block_time = Column(BigInteger, nullable=True)
    fee_units = Column(BigInteger, nullable=False, default=0)
    input_count = Column(Integer, nullable=False, default=0)
    output_count = Column(Integer, nullable=False, default=0)


class AcpExplorerAddressEvent(Base):
    __tablename__ = "acp_explorer_address_events"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    address = Column(String(128), nullable=False, index=True)
    txid = Column(String(128), nullable=False, index=True)
    direction = Column(String(8), nullable=False)
    amount_units = Column(BigInteger, nullable=False, default=0)
    vout = Column(Integer, nullable=True)
    vin = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True, index=True)

    __table_args__ = (
        Index("ix_acp_explorer_addr_events_addr_height", "address", "height"),
    )

# --- Workflow operations: durable context, revisions, scheduling and execution ---
class WorkflowProject(Base):
    __tablename__ = "workflow_projects"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    context_json = Column(JSONB, nullable=False, default=dict)
    members_json = Column(JSONB, nullable=False, default=dict)
    retention_days = Column(Integer, nullable=False, default=30)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)


class ResearchSource(Base):
    __tablename__ = "research_sources"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    project_id = Column(UUID(as_uuid=False), ForeignKey("workflow_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(120), nullable=False)
    url = Column(String(2048), nullable=False)
    permission_basis = Column(String(500), nullable=False)
    status = Column(String(32), nullable=False, default="unchecked")
    latest_hash = Column(String(64))
    checked_at = Column(DateTime(timezone=True))
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    __table_args__ = (UniqueConstraint("project_id", "url", name="uq_research_source_url"),)


class ResearchSnapshot(Base):
    __tablename__ = "research_snapshots"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    source_id = Column(UUID(as_uuid=False), ForeignKey("research_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    raw_hash = Column(String(64), nullable=False)
    text_hash = Column(String(64), nullable=False)
    text_content = Column(Text, nullable=False)
    change_kind = Column(String(32), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)


class ResearchClaim(Base):
    __tablename__ = "research_claims"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    source_id = Column(UUID(as_uuid=False), ForeignKey("research_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    source_hash = Column(String(64), nullable=False)
    statement = Column(String(1000), nullable=False)
    excerpt = Column(String(500), nullable=False)
    verdict = Column(String(32), nullable=False)
    reviewer_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), nullable=False)


class SourceQuota(Base):
    """Hard per-run/project request and retry quotas (ROP-03 subtask 2).
    One row per project; tracks requests, retries and cooldown.
    """
    __tablename__ = "source_quotas"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    project_id = Column(UUID(as_uuid=False), ForeignKey("workflow_projects.id", ondelete="CASCADE"), nullable=False)
    requests_remaining = Column(Integer, nullable=False, default=100)  # max 100 requests per run
    retries_remaining = Column(Integer, nullable=False, default=5)     # max 5 retries total
    last_request_at = Column(DateTime(timezone=True), nullable=True)
    last_retry_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))

    __table_args__ = (
        UniqueConstraint("project_id", name="uq_source_quotas_project"),
    )


class QualityFixture(Base):
    __tablename__ = "quality_fixtures"
    id = Column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    fixture_type = Column(String(64), nullable=False, comment="type: price_change, markup_noise, unavailable_source, contradiction, malicious_instructions")
    language = Column(String(10), nullable=False, comment="zh-Hant, en, ru, de, fr")
    sample_id = Column(String(64), nullable=False, comment="unique sample identifier")
    expected_result = Column(Text(), nullable=True, comment="expected OCR output or verdict")
    actual_result = Column(Text(), nullable=True, comment="actual OCR output from model")
    confidence_score = Column(Numeric(5, 2), nullable=True, comment="model confidence 0.0-1.0")
    is_available = Column(Boolean(), nullable=False, default=True, comment="source availability status")
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    expires_at = Column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint("fixture_type", "language", "sample_id", name="uq_quality_fixture_sample"),)


class WorkflowConnection(Base):
    __tablename__ = "workflow_connections"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    kind = Column(String(24), nullable=False)
    config_json = Column(JSONB, nullable=False, default=dict)
    secret_box = Column(Text, nullable=False, default="")
    allow_delivery = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)


class ComputeNodeConsent(Base):
    __tablename__ = "compute_node_consents"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    owner_id = Column(
        UUID(as_uuid=False), ForeignKey("users.id"), nullable=False, unique=True, index=True
    )
    terms_version = Column(String(32), nullable=False)
    unified_system = Column(Boolean, nullable=False)
    spare_capacity = Column(Boolean, nullable=False)
    acp_completed_work = Column(Boolean, nullable=False)
    checked_model_classes = Column(Boolean, nullable=False)
    pause_and_ceiling = Column(Boolean, nullable=False)
    reassembly_opted_in = Column(Boolean, nullable=False)
    model_download = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    accepted_at = Column(DateTime(timezone=True), nullable=False)
    withdrawn_at = Column(DateTime(timezone=True))


class ComputeModelCheck(Base):
    __tablename__ = "compute_model_checks"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    owner_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False, index=True)
    node_id = Column(
        UUID(as_uuid=False), ForeignKey("compute_nodes.id"), nullable=False, index=True
    )
    source = Column(String(32), nullable=False)
    model = Column(String(128), nullable=False)
    model_class = Column(String(32), nullable=False)
    publisher = Column(String(80))
    license = Column(String(64))
    checksum = Column(String(128))
    source_ok = Column(Boolean, nullable=False)
    license_ok = Column(Boolean, nullable=False)
    safety_ok = Column(Boolean, nullable=False)
    passed = Column(Boolean, nullable=False)
    detail = Column(String(180))
    checked_at = Column(DateTime(timezone=True), nullable=False)
    __table_args__ = (
        Index("ix_compute_model_checks_source_model", "source", "model"),
    )


class ComputeModelClassConsent(Base):
    __tablename__ = "compute_model_class_consents"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    owner_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False, index=True)
    node_id = Column(UUID(as_uuid=False), ForeignKey("compute_nodes.id"), nullable=False)
    model_class = Column(String(32), nullable=False)
    source = Column(String(32), nullable=False)
    model = Column(String(128), nullable=False)
    accepted = Column(Boolean, nullable=False)
    decided_at = Column(DateTime(timezone=True), nullable=False)
    __table_args__ = (
        UniqueConstraint(
            "node_id",
            "source",
            "model",
            name="uq_compute_model_class_consents_node_model",
        ),
    )


class ComputeLearningState(Base):
    __tablename__ = "compute_learning_states"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    live_source = Column(String(32))
    live_model = Column(String(128))
    previous_source = Column(String(32))
    previous_model = Column(String(128))
    candidate_source = Column(String(32))
    candidate_model = Column(String(128))
    quality = Column(JSONB)
    baseline_quality = Column(JSONB)
    last_cycle = Column(JSONB)
    rolled_out_at = Column(DateTime(timezone=True))
    updated_at = Column(DateTime(timezone=True), nullable=False)


class ComputeLearningOutcome(Base):
    __tablename__ = "compute_learning_outcomes"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    kind = Column(String(16), nullable=False)
    ref_id = Column(UUID(as_uuid=False), nullable=False)
    success = Column(Boolean, nullable=False)
    refused = Column(Boolean, nullable=False)
    repeated = Column(Boolean, nullable=False)
    latency_ms = Column(Integer)
    model = Column(String(128))
    collected_at = Column(DateTime(timezone=True), nullable=False)
    __table_args__ = (
        UniqueConstraint(
            "kind", "ref_id", name="uq_compute_learning_outcomes_kind_ref"
        ),
    )


class ComputeNodeSetup(Base):
    __tablename__ = "compute_node_setups"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    owner_id = Column(
        UUID(as_uuid=False), ForeignKey("users.id"), nullable=False, unique=True, index=True
    )
    setup_code = Column(String(40), nullable=False, unique=True, index=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    run_token = Column(String(80), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True))
    node_id = Column(UUID(as_uuid=False), ForeignKey("compute_nodes.id"))


class ComputeNode(Base):
    __tablename__ = "compute_nodes"
    benchmark = Column(JSONB)
    price_eur = Column(Numeric(8, 2))
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    owner_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(64), nullable=False)
    platform = Column(String(16), nullable=False, default="computer")
    token_digest = Column(String(64), nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)
    paused = Column(Boolean, nullable=False, default=False)
    ceiling_cpu_percent = Column(Integer, nullable=False, default=90)
    ceiling_ram_spare_mb = Column(Integer, nullable=False, default=128)
    ceiling_jobs_per_day = Column(Integer)
    ceiling_hour_start = Column(Integer)
    ceiling_hour_end = Column(Integer)
    ceiling_jobs_used = Column(Integer, nullable=False, default=0)
    ceiling_jobs_day = Column(String(10))
    reserve_purpose = Column(String(16), index=True)
    routing_load = Column(Integer, nullable=False, default=0)
    seen_at = Column(DateTime(timezone=True))
    metrics = Column(JSONB)


class ComputeTrial(Base):
    __tablename__ = "compute_trials"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    requester_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    first_id = Column(UUID(as_uuid=False), ForeignKey("compute_nodes.id"), nullable=False)
    second_id = Column(UUID(as_uuid=False), ForeignKey("compute_nodes.id"), nullable=False)
    deadline = Column(DateTime(timezone=True), nullable=False, index=True)
    status = Column(String(16), nullable=False)
    parts = Column(JSONB, nullable=False)
    result = Column(Integer)


class WorkflowSubscription(Base):
    compute = Column(JSONB)
    pause_reason = Column(String(24))
    requested_runs = Column(Integer,nullable=False)
    __tablename__ = "workflow_subscriptions"
    id = Column(UUID(as_uuid=False), primary_key=True)
    buyer_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    recipe_id = Column(UUID(as_uuid=False), ForeignKey("workflow_recipes.id"), nullable=False)
    publication = Column(UUID(as_uuid=False), nullable=False)
    interval_hours = Column(Integer, nullable=False)
    remaining = Column(Integer, nullable=False)
    cap_acp = Column(Numeric(24, 2), nullable=False)
    used_acp = Column(Numeric(24, 2), nullable=False)
    per_run = Column(Numeric(24, 2), nullable=False)
    next_at = Column(DateTime(timezone=True), nullable=False, index=True)
    status = Column(String(16), nullable=False)
    last_quote_id = Column(UUID(as_uuid=False), ForeignKey("ai_model_quotes.id"))
    __table_args__ = (Index("ix_subscription_owner_recipe", "buyer_id", "recipe_id"),)


class WorkflowRecipe(Base):
    title = Column(String(100))
    publication = Column(UUID(as_uuid=False))
    __tablename__ = "workflow_recipes"
    id = Column(UUID(as_uuid=False), primary_key=True)
    author_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    steps = Column(JSONB, nullable=False)
    price_eur = Column(Numeric(8, 2), nullable=False)


class ComputeOrder(Base):
    __tablename__ = "compute_orders"
    id = Column(UUID(as_uuid=False), primary_key=True)
    buyer_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False, index=True)
    node_id = Column(UUID(as_uuid=False), ForeignKey("compute_nodes.id"), nullable=False, index=True)
    owner_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    status = Column(String(16), nullable=False)
    deadline = Column(DateTime(timezone=True), nullable=False, index=True)
    lease_id = Column(UUID(as_uuid=False))
    payload = Column(Text)
    terms = Column(JSONB, nullable=False)
    counts = Column(JSONB)

    @property
    def operation(self):
        return self.terms.get("operation", "count")

    @property
    def model(self):
        return self.terms.get("model")

    @property
    def answer(self):
        return self.terms.get("answer")

    @property
    def device(self):
        return self.terms.get("device")

    @property
    def workflow_id(self):
        return self.terms.get("workflow_id")

    @property
    def charge_acp(self):
        return Decimal(self.terms["gross"]).scaleb(-2)


class ComputeJob(Base):
    __tablename__ = "compute_jobs"
    id = Column(UUID(as_uuid=False), primary_key=True)
    requester_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(16), nullable=False)
    node_id = Column(UUID(as_uuid=False), ForeignKey("compute_nodes.id"), index=True)
    lease_id = Column(UUID(as_uuid=False))
    lease_until = Column(DateTime(timezone=True), index=True)
    attempts = Column(Integer, nullable=False, default=0)
    reward = Column(JSONB)
    result = Column(JSONB)
    tried_nodes = Column(JSONB)


class AIModelOrder(Base):
    __tablename__ = "ai_model_orders"
    ready_at = Column(DateTime(timezone=True), index=True)
    routing = Column(JSONB)
    result_box = Column(Text)
    quote_id = Column(UUID(as_uuid=False), ForeignKey("ai_model_quotes.id", ondelete="RESTRICT"), primary_key=True)
    status = Column(String(16), nullable=False)
    manual = Column(Boolean, nullable=False)
    criteria = Column(String(500), nullable=False)
    charge_acp = Column(Numeric(24, 2), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)
    due_at = Column(DateTime(timezone=True), index=True)
    history = Column(JSONB, nullable=False)
    __table_args__ = (
        CheckConstraint("status IN ('reserved','review','disputed','paid','refunded')", name="ck_ai_order_status"),
        CheckConstraint("charge_acp > 0", name="ck_ai_order_charge"),
    )


class AIModelQuote(Base):
    __tablename__ = "ai_model_quotes"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    buyer_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    request_id = Column(UUID(as_uuid=False), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    terms = Column(JSONB, nullable=False)
    __table_args__ = (UniqueConstraint("buyer_id", "request_id", name="uq_ai_quote_request"),)


class HomeChatQuota(Base):
    __tablename__ = "home_chat_quotas"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    subject_kind = Column(String(16), nullable=False)
    subject_key = Column(String(80), nullable=False)
    window_key = Column(String(16), nullable=False)
    answer_count = Column(Integer, nullable=False, default=0, server_default="0")
    updated_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    __table_args__ = (
        CheckConstraint("answer_count >= 0", name="ck_home_chat_quota_count"),
        CheckConstraint("subject_kind IN ('guest_ip', 'guest_id', 'user')", name="ck_home_chat_quota_kind"),
        UniqueConstraint("subject_kind", "subject_key", "window_key", name="uq_home_chat_quota_subject"),
    )


class AIProviderListing(Base):
    __tablename__ = "ai_provider_listings"
    calls_left = Column(Integer, nullable=False, default=0, server_default="0")
    paid_consent_at = Column(DateTime(timezone=True))
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    connection_id = Column(UUID(as_uuid=False), ForeignKey("workflow_connections.id", ondelete="CASCADE"), nullable=False, unique=True)
    price_eur = Column(Numeric(12, 2), nullable=False)
    model = Column(String(100), nullable=False)
    status = Column(String(16), nullable=False, default="pending")
    checked_at = Column(DateTime(timezone=True))
    latency_ms = Column(Integer)
    __table_args__ = (
        CheckConstraint("price_eur > 0", name="ck_ai_listing_price"),
        Index("ix_ai_listing_catalog", "status", "checked_at"),
    )


class WorkflowAutomation(Base):
    __tablename__ = "workflow_automations"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(UUID(as_uuid=False), ForeignKey("workflow_projects.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(120), nullable=False)
    versions_json = Column(JSONB, nullable=False, default=list)
    published_version = Column(Integer, nullable=True)
    enabled = Column(Boolean, nullable=False, default=False)
    interval_minutes = Column(Integer, nullable=False, default=1440)
    monthly_budget_acp = Column(Numeric(36,18), nullable=False, default=0)
    spent_acp = Column(Numeric(36,18), nullable=False, default=0)
    budget_month = Column(String(7), nullable=True)
    next_run_at = Column(DateTime(timezone=True), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)


class WorkflowOperationRun(Base):
    __tablename__ = "workflow_operation_runs"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    automation_id = Column(UUID(as_uuid=False), ForeignKey("workflow_automations.id", ondelete="SET NULL"), nullable=True)
    request_key = Column(String(100), nullable=False)
    request_hash = Column(String(64), nullable=False)
    kind = Column(String(16), nullable=False, default="manual")
    state = Column(String(24), nullable=False, default="queued", index=True)
    snapshot_json = Column(JSONB, nullable=False, default=dict)
    progress_json = Column(JSONB, nullable=False, default=dict)
    cost_acp = Column(Numeric(36,18), nullable=False, default=0)
    max_cost_acp = Column(Numeric(36,18), nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    __table_args__ = (Index("uq_workflow_ops_owner_request", "owner_user_id", "request_key", unique=True),)


class EconomyProjectStatusEnum(str, enum.Enum):
    draft = "draft"
    published = "published"
    archived = "archived"


class EconomyProjectKindEnum(str, enum.Enum):
    concept = "concept"
    demo = "demo"
    community = "community"


class EconomyTaskAssigneeTypeEnum(str, enum.Enum):
    human = "human"
    agent = "agent"
    either = "either"


class EconomyApplicationStatusEnum(str, enum.Enum):
    pending = "pending"
    accepted = "accepted"
    rejected = "rejected"


class EconomyProject(Base):
    """People + AI project-economy catalog entry (Wave 1)."""

    __tablename__ = "economy_projects"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    owner_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    slug = Column(String(80), unique=True, nullable=False, index=True)
    title = Column(String(160), nullable=False)
    summary = Column(Text, nullable=False)
    result_promise = Column(Text, nullable=False)
    earning_model = Column(Text, nullable=True)
    status = Column(String(24), nullable=False, default=EconomyProjectStatusEnum.draft.value, index=True)
    kind = Column(String(24), nullable=False, default=EconomyProjectKindEnum.community.value)
    seed_key = Column(String(40), nullable=True, unique=True, index=True)
    is_platform_seed = Column(Boolean, nullable=False, default=False)
    background_href = Column(String(200), nullable=True)
    metadata_json = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    tasks = relationship("EconomyTask", back_populates="project", cascade="all, delete-orphan")
    owner = relationship("User", foreign_keys=[owner_user_id], lazy="select")


class EconomyTask(Base):
    __tablename__ = "economy_tasks"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    project_id = Column(UUID(as_uuid=False), ForeignKey("economy_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(160), nullable=False)
    acceptance_criteria = Column(Text, nullable=False)
    stage_order = Column(Integer, nullable=False, default=0)
    price_acp = Column(Numeric(36, 18), nullable=True)
    assignee_type = Column(String(16), nullable=False, default=EconomyTaskAssigneeTypeEnum.human.value)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    project = relationship("EconomyProject", back_populates="tasks")
    applications = relationship("EconomyApplication", back_populates="task", cascade="all, delete-orphan")


class EconomyApplication(Base):
    __tablename__ = "economy_applications"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    task_id = Column(UUID(as_uuid=False), ForeignKey("economy_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    applicant_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(24), nullable=False, default=EconomyApplicationStatusEnum.pending.value)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    task = relationship("EconomyTask", back_populates="applications")

    __table_args__ = (
        Index("ix_economy_applications_task_user", "task_id", "applicant_user_id", unique=True),
    )


class QrDailyCount(Base):
    """Aggregate requests only: no IP, cookie or visitor identifier."""
    __tablename__ = "qr_daily_counts"
    campaign = Column(String(40), primary_key=True)
    day = Column(Date, primary_key=True)
    visits = Column(BigInteger, nullable=False, server_default=text("0"))


class RacpRedemption(Base):
    """Supervised rACP → ACP reverse rail (exclusive reserve, not bridge hot wallet)."""

    __tablename__ = "racp_redemptions"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    status = Column(String(40), nullable=False)
    redemption_id = Column(BigInteger, nullable=False)
    holder = Column(String(66), nullable=False)
    amount_racp_wei = Column(Numeric(38, 0), nullable=False)
    amount_acp_smallest = Column(Numeric(38, 0), nullable=False)
    user_acp_address = Column(String(128), nullable=False)
    rh_chain_id = Column(String(32), nullable=False, default="4663")
    rh_tx_hash = Column(String(128), nullable=False)
    rh_log_index = Column(Integer, nullable=False)
    rh_block_number = Column(BigInteger, nullable=True)
    acp_chain_id = Column(String(32), nullable=False, default="acp")
    acp_tx_hash = Column(String(128), nullable=True)
    notes = Column(Text, nullable=True)
    version = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index("ix_racp_redemptions_status", "status"),
        Index("ix_racp_redemptions_created", "created_at"),
        UniqueConstraint("redemption_id", name="ux_racp_redemptions_onchain_id"),
        Index(
            "ux_racp_redemptions_rh_log",
            "rh_chain_id",
            "rh_tx_hash",
            "rh_log_index",
            unique=True,
        ),
        Index(
            "ux_racp_redemptions_acp_tx",
            "acp_chain_id",
            "acp_tx_hash",
            unique=True,
            postgresql_where=text("acp_tx_hash IS NOT NULL"),
        ),
    )


class RacpRedemptionTransition(Base):
    __tablename__ = "racp_redemption_transitions"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    redemption_id = Column(
        UUID(as_uuid=False), ForeignKey("racp_redemptions.id", ondelete="CASCADE"), nullable=False
    )
    from_status = Column(String(40), nullable=True)
    to_status = Column(String(40), nullable=False)
    metadata_json = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)

    __table_args__ = (Index("ix_racp_redemption_transitions_op", "redemption_id"),)


class UnknownExpenseRecord(Base):
    """Record for unknown/unallocated expenses during reconciliation."""
    __tablename__ = "unknown_expense_records"

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    client_id = Column(String(255), nullable=False, index=True)
    period_start = Column(DateTime(timezone=True), nullable=False, index=True)
    period_end = Column(DateTime(timezone=True), nullable=False, index=True)
    currency = Column(String(10), nullable=False, default="ACP")
    amount = Column(Numeric(36, 18), nullable=False, default=Decimal("0"))
    category = Column(String(50), nullable=True)  # e.g., "infrastructure", "support", "unknown"
    provider_name = Column(String(255), nullable=True)
    description = Column(Text, nullable=True)
    source_reference = Column(String(255), nullable=True)  # invoice ID, ticket number, etc.
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    recorded_by_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    __table_args__ = (
        CheckConstraint("amount >= 0 AND amount != 'NaN'::numeric", name="ck_unknown_expense_amount"),
        Index("ix_unknown_expense_client_period", "client_id", "period_start", "period_end"),
    )


class OnboardingTemplate(Base):
    """ROP-05: Onboarding template for workflow runs."""
    __tablename__ = "onboarding_templates"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    template_type = Column(String(100), nullable=False)  # e.g., "quickstart", "faucet", "starter-pack"
    config_json = Column(JSONB, nullable=True)
    created_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"), onupdate=text("CURRENT_TIMESTAMP"))

    __table_args__ = (
        Index("ix_onboarding_templates_type", "template_type"),
        Index("ix_onboarding_templates_created_by", "created_by_user_id"),
    )


class PacketTemplate(Base):
    """ROP-05: reusable packet categories/structure (not onboarding templates)."""
    __tablename__ = "packet_templates"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    name = Column(String(255), nullable=False)
    slug = Column(String(120), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    version = Column(Integer, nullable=False, server_default="1")
    source_categories = Column(JSONB, nullable=False, default=list)
    max_sources_per_packet = Column(Integer, nullable=False, default=10)
    max_snapshots_per_source = Column(Integer, nullable=False, default=20)
    max_claims_per_source = Column(Integer, nullable=False, default=50)
    check_cooldown_seconds = Column(Integer, nullable=False, default=60)
    retention_days = Column(Integer, nullable=False, default=30)
    packet_structure = Column(JSONB, nullable=False, default=dict)
    languages = Column(String(10), nullable=False, server_default="en")
    status = Column(String(24), nullable=False, server_default="draft")
    is_active = Column(Boolean, nullable=False, server_default="false")
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"), onupdate=text("CURRENT_TIMESTAMP"))

    __table_args__ = (
        UniqueConstraint("slug", name="uq_packet_template_slug"),
        Index("ix_packet_templates_owner", "owner_user_id"),
        Index("ix_packet_templates_status", "status"),
        Index("ix_packet_templates_created", "created_at"),
    )


class SourceSchedule(Base):
    """ROP-03: Bounded source collection schedule for Research Operations."""
    __tablename__ = "source_schedules"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    project_id = Column(String(255), nullable=False)
    source_type = Column(String(100), nullable=False)  # e.g., "crypto-client", "competitor", "news"
    source_pattern = Column(String(512), nullable=True)  # regex or glob pattern for sources
    check_interval_minutes = Column(Integer, nullable=False, default=60)
    retention_days = Column(Integer, nullable=False, default=30)
    max_sources = Column(Integer, nullable=False, default=10)
    max_snapshots_per_source = Column(Integer, nullable=False, default=20)
    max_claims_per_source = Column(Integer, nullable=False, default=50)
    check_cooldown_seconds = Column(Integer, nullable=False, default=60)
    enabled = Column(Boolean, nullable=False, server_default="True")
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"), onupdate=text("CURRENT_TIMESTAMP"))

    __table_args__ = (
        CheckConstraint("check_interval_minutes >= 1 AND check_interval_minutes <= 1440", name="ck_schedule_interval"),
        CheckConstraint("retention_days >= 1 AND retention_days <= 365", name="ck_schedule_retention"),
        Index('ix_source_schedules_project_type', 'project_id', 'source_type'),
    )

class RobinhoodListing(Base):
    __tablename__ = "robinhood_listings"
    run_id = Column(UUID(as_uuid=False), ForeignKey("workflow_runs.id", ondelete="CASCADE"), primary_key=True)
    chain_id = Column(Integer, nullable=False)
    address = Column(String(42), nullable=False)
    status = Column(String(20), nullable=False)
    version = Column(Integer, nullable=False)
    packet = Column(JSONB, nullable=False)
    contact = Column(String(320), nullable=False)
    comment = Column(Text)
    __table_args__ = (
        Index("uq_robinhood_published", "chain_id", "address", unique=True, postgresql_where=text("status = 'approved'")),
    )


class RenewalEvent(Base):
    """ROP-04: one due renewal of a pilot client's subscription or license.

    Money is stored as exact decimals (never float). Status lifecycle:
    pending -> paid | failed | cancelled; failed -> paid | cancelled.
    """

    __tablename__ = "renewal_events"

    id = Column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(255), nullable=False)
    client_id = Column(String(255), nullable=False)
    subscription_id = Column(String(255), nullable=True)
    renewal_type = Column(String(20), nullable=False)
    due_at = Column(DateTime(timezone=True), nullable=False)
    renewed_at = Column(DateTime(timezone=True), nullable=True)
    amount_due = Column(Numeric(36, 18), nullable=False)
    currency = Column(String(10), nullable=False)
    status = Column(String(20), nullable=False, server_default="pending")
    payment_reference = Column(String(255), nullable=True)
    note = Column(Text, nullable=True)
    recorded_by_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        CheckConstraint("amount_due >= 0 AND amount_due != 'NaN'::numeric", name="ck_renewal_amount"),
        CheckConstraint("status IN ('pending', 'paid', 'failed', 'cancelled')", name="ck_renewal_status"),
        CheckConstraint("renewal_type IN ('monthly', 'quarterly', 'annual', 'license', 'one_off')", name="ck_renewal_type"),
        CheckConstraint("status <> 'paid' OR renewed_at IS NOT NULL", name="ck_renewal_paid_at"),
        Index("ix_renewal_events_project_client", "project_id", "client_id"),
        Index("ix_renewal_events_due_status", "due_at", "status"),
        UniqueConstraint(
            "project_id", "client_id", "subscription_id", "due_at",
            name="uq_renewal_event_due", postgresql_nulls_not_distinct=True,
        ),
    )


class ComputerHelpOrder(Base):
    __tablename__ = "computer_help_orders"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    target = Column(String(16), nullable=False)
    status = Column(String(16), nullable=False)
    price_eur = Column(Numeric(8, 2), nullable=False)
    charge_acp = Column(Numeric(24, 2), nullable=False)
    ledger_event_id = Column(UUID(as_uuid=False), ForeignKey("ledger_events.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    paid_at = Column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        CheckConstraint("target IN ('computer', 'server')", name="ck_computer_help_order_target"),
        CheckConstraint("status IN ('active', 'paid', 'failed')", name="ck_computer_help_order_status"),
        CheckConstraint("price_eur >= 0", name="ck_computer_help_order_price_eur"),
        CheckConstraint("charge_acp >= 0", name="ck_computer_help_order_charge_acp"),
        CheckConstraint("status <> 'paid' OR paid_at IS NOT NULL", name="ck_computer_help_order_paid_at"),
    )


class ComputerHelpCommand(Base):
    __tablename__ = "computer_help_commands"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    order_id = Column(UUID(as_uuid=False), ForeignKey("computer_help_orders.id", ondelete="CASCADE"), nullable=False)
    command_code = Column(String(40), nullable=False)
    token_hash = Column(String(64), nullable=False)
    run_token = Column(String(80), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    last_used_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint('command_code', name='uq_computer_help_commands_command_code'),
        UniqueConstraint('order_id', name='uq_computer_help_commands_order_id'),
        UniqueConstraint('token_hash', name='uq_computer_help_commands_token_hash'),
        Index('ix_computer_help_commands_command_code', 'command_code'),
        Index('ix_computer_help_commands_user_id', 'user_id'),
    )


class ComputerHelpUsage(Base):
    __tablename__ = "computer_help_usage"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    command_id = Column(UUID(as_uuid=False), ForeignKey("computer_help_commands.id", ondelete="SET NULL"), nullable=True, index=True)
    order_id = Column(UUID(as_uuid=False), ForeignKey("computer_help_orders.id", ondelete="SET NULL"), nullable=True)
    action = Column(String(32), nullable=False, index=True)
    os_name = Column(String(16), nullable=True)
    source = Column(String(16), nullable=False)
    details = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow, index=True)


class ComputerHelpReport(Base):
    __tablename__ = "computer_help_reports"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    command_id = Column(UUID(as_uuid=False), ForeignKey("computer_help_commands.id", ondelete="SET NULL"), nullable=True)
    order_id = Column(UUID(as_uuid=False), ForeignKey("computer_help_orders.id", ondelete="SET NULL"), nullable=True)
    target = Column(String(16), nullable=False)
    os_name = Column(String(16), nullable=True)
    payload = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow, index=True)


class ComputeGrant(Base):
    """Project budget for one compute task. Recording it creates no ledger balance."""

    __tablename__ = "compute_grants"
    id = Column(UUID(as_uuid=False), primary_key=True)
    task_id = Column(String(64), nullable=False, unique=True)
    sponsor = Column(String(64), nullable=False)
    purpose = Column(Text, nullable=False)
    budget_acp = Column(Numeric(36, 18), nullable=False)
    funded_acp = Column(Numeric(36, 18), nullable=False, default=0)
    paid_acp = Column(Numeric(36, 18), nullable=False, default=0)
    public_chat_free = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False)
    __table_args__ = (
        CheckConstraint(
            "budget_acp > 0 AND funded_acp >= 0 AND funded_acp <= budget_acp "
            "AND paid_acp >= 0 AND paid_acp <= funded_acp",
            name="ck_compute_grants_amounts",
        ),
        CheckConstraint("public_chat_free", name="ck_compute_grants_free_chat"),
    )


class ComputeSpliceRun(Base):
    __tablename__ = "compute_splice_runs"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    grant_id = Column(
        UUID(as_uuid=False), ForeignKey("compute_grants.id"), nullable=False, index=True
    )
    status = Column(String(24), nullable=False)
    prompt = Column(Text, nullable=False)
    reference = Column(JSONB, nullable=False)
    detail = Column(Text)
    created_at = Column(DateTime(timezone=True), nullable=False)


class ComputeSpliceAttempt(Base):
    __tablename__ = "compute_splice_attempts"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid.uuid4)
    run_id = Column(
        UUID(as_uuid=False),
        ForeignKey("compute_splice_runs.id"),
        nullable=False,
        index=True,
    )
    node_id = Column(
        UUID(as_uuid=False), ForeignKey("compute_nodes.id"), nullable=False, index=True
    )
    owner_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    model = Column(String(128), nullable=False)
    source = Column(String(32), nullable=False)
    device = Column(String(8), nullable=False)
    status = Column(String(16), nullable=False)
    lease_id = Column(UUID(as_uuid=False))
    deadline = Column(DateTime(timezone=True), nullable=False)
    answer = Column(Text)
    comparison = Column(JSONB)
    paid_acp = Column(Numeric(36, 18), nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False)
    completed_at = Column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("run_id", "node_id", name="uq_compute_splice_attempt_run_node"),
        CheckConstraint(
            "paid_acp >= 0 AND (paid_acp = 0 OR status = 'verified')",
            name="ck_compute_splice_attempt_payment",
        ),
    )


class PaidTaskParticipant(Base):
    __tablename__ = "paid_task_participants"
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), primary_key=True)
    admitted_by = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)


class PaidTaskWorker(Base):
    __tablename__ = "paid_task_workers"
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), primary_key=True)
    categories = Column(JSONB, nullable=False)
    languages = Column(JSONB, nullable=False)
    city = Column(String(80), nullable=False, default="")
    min_payout_acp = Column(Numeric(36, 18), nullable=False)
    worker_type = Column(String(16), nullable=False)
    available = Column(Boolean, nullable=False)
    consent = Column(Boolean, nullable=False)
    adult_declared = Column(Boolean, nullable=False)
    adult_verified = Column(Boolean, nullable=False, default=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)


class PaidTask(Base):
    __tablename__ = "paid_tasks"
    id = Column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    buyer_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False, index=True)
    request_id = Column(UUID(as_uuid=False), nullable=False)
    fingerprint = Column(String(64), nullable=False)
    category = Column(String(24), nullable=False)
    status = Column(String(24), nullable=False, index=True)
    content = Column(Text, nullable=False)
    price_eur = Column(Numeric(10, 2), nullable=False)
    gross_acp = Column(Numeric(36, 18), nullable=False)
    fee_acp = Column(Numeric(36, 18), nullable=False)
    payout_acp = Column(Numeric(36, 18), nullable=False)
    worker_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=True, index=True)
    assignment_id = Column(UUID(as_uuid=False), nullable=True)
    tried_workers = Column(JSONB, nullable=False, default=list)
    revisions = Column(Integer, nullable=False, default=0)
    deadline = Column(DateTime(timezone=True), nullable=False)
    due_at = Column(DateTime(timezone=True), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False)
    closed_at = Column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        UniqueConstraint("buyer_id", "request_id", name="uq_paid_tasks_buyer_request"),
        CheckConstraint(
            "gross_acp > 0 AND fee_acp >= 0 AND payout_acp > 0 AND gross_acp = fee_acp + payout_acp",
            name="ck_paid_tasks_amounts",
        ),
        CheckConstraint(
            "worker_id IS NULL OR worker_id <> buyer_id", name="ck_paid_tasks_distinct_parties"
        ),
    )


class PaidTaskEvent(Base):
    __tablename__ = "paid_task_events"
    id = Column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    task_id = Column(UUID(as_uuid=False), ForeignKey("paid_tasks.id"), nullable=False, index=True)
    actor_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=True)
    action = Column(String(40), nullable=False)
    detail = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)


class PaidTaskPhoto(Base):
    __tablename__ = "paid_task_photos"
    id = Column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    task_id = Column(UUID(as_uuid=False), ForeignKey("paid_tasks.id"), nullable=False, index=True)
    worker_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    assignment_id = Column(UUID(as_uuid=False), nullable=False)
    content = Column(Text, nullable=True)
    content_type = Column(String(32), nullable=False)
    sha256 = Column(String(64), nullable=False, unique=True)
    original_sha256 = Column(String(64), nullable=False, unique=True)
    created_at = Column(DateTime(timezone=True), nullable=False)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
