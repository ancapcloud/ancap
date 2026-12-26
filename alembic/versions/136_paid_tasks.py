"""Closed pilot for paid digital and physical tasks.

Revision ID: 136_paid_tasks
Revises: 135_splice_compute_grant
"""

import sqlalchemy as sa

from alembic import op

revision = "136_paid_tasks"
down_revision = "135_splice_compute_grant"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text('CREATE TABLE paid_task_participants (\n\tuser_id UUID NOT NULL, \n\tadmitted_by UUID NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (user_id), \n\tFOREIGN KEY(user_id) REFERENCES users (id), \n\tFOREIGN KEY(admitted_by) REFERENCES users (id)\n)'))
    op.execute(sa.text('CREATE TABLE paid_task_workers (\n\tuser_id UUID NOT NULL, \n\tcategories JSONB NOT NULL, \n\tlanguages JSONB NOT NULL, \n\tcity VARCHAR(80) NOT NULL, \n\tmin_payout_acp NUMERIC(36, 18) NOT NULL, \n\tworker_type VARCHAR(16) NOT NULL, \n\tavailable BOOLEAN NOT NULL, \n\tconsent BOOLEAN NOT NULL, \n\tadult_declared BOOLEAN NOT NULL, \n\tadult_verified BOOLEAN NOT NULL, \n\tupdated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (user_id), \n\tFOREIGN KEY(user_id) REFERENCES users (id)\n)'))
    op.execute(sa.text('CREATE TABLE paid_tasks (\n\tid UUID NOT NULL, \n\tbuyer_id UUID NOT NULL, \n\trequest_id UUID NOT NULL, \n\tfingerprint VARCHAR(64) NOT NULL, \n\tcategory VARCHAR(24) NOT NULL, \n\tstatus VARCHAR(24) NOT NULL, \n\tcontent TEXT NOT NULL, \n\tprice_eur NUMERIC(10, 2) NOT NULL, \n\tgross_acp NUMERIC(36, 18) NOT NULL, \n\tfee_acp NUMERIC(36, 18) NOT NULL, \n\tpayout_acp NUMERIC(36, 18) NOT NULL, \n\tworker_id UUID, \n\tassignment_id UUID, \n\ttried_workers JSONB NOT NULL, \n\trevisions INTEGER NOT NULL, \n\tdeadline TIMESTAMP WITH TIME ZONE NOT NULL, \n\tdue_at TIMESTAMP WITH TIME ZONE, \n\tstarted_at TIMESTAMP WITH TIME ZONE, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tclosed_at TIMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_paid_tasks_buyer_request UNIQUE (buyer_id, request_id), \n\tCONSTRAINT ck_paid_tasks_amounts CHECK (gross_acp > 0 AND fee_acp >= 0 AND payout_acp > 0 AND gross_acp = fee_acp + payout_acp), \n\tCONSTRAINT ck_paid_tasks_distinct_parties CHECK (worker_id IS NULL OR worker_id <> buyer_id), \n\tFOREIGN KEY(buyer_id) REFERENCES users (id), \n\tFOREIGN KEY(worker_id) REFERENCES users (id)\n)'))
    op.execute(sa.text('CREATE INDEX ix_paid_tasks_buyer_id ON paid_tasks (buyer_id)'))
    op.execute(sa.text('CREATE INDEX ix_paid_tasks_status ON paid_tasks (status)'))
    op.execute(sa.text('CREATE INDEX ix_paid_tasks_worker_id ON paid_tasks (worker_id)'))
    op.execute(sa.text('CREATE TABLE paid_task_events (\n\tid UUID NOT NULL, \n\ttask_id UUID NOT NULL, \n\tactor_id UUID, \n\taction VARCHAR(40) NOT NULL, \n\tdetail TEXT NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(task_id) REFERENCES paid_tasks (id), \n\tFOREIGN KEY(actor_id) REFERENCES users (id)\n)'))
    op.execute(sa.text('CREATE INDEX ix_paid_task_events_task_id ON paid_task_events (task_id)'))
    op.execute(sa.text('CREATE TABLE paid_task_photos (\n\tid UUID NOT NULL, \n\ttask_id UUID NOT NULL, \n\tworker_id UUID NOT NULL, \n\tassignment_id UUID NOT NULL, \n\tcontent TEXT, \n\tcontent_type VARCHAR(32) NOT NULL, \n\tsha256 VARCHAR(64) NOT NULL, \n\toriginal_sha256 VARCHAR(64) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tdeleted_at TIMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(task_id) REFERENCES paid_tasks (id), \n\tFOREIGN KEY(worker_id) REFERENCES users (id), \n\tUNIQUE (sha256), \n\tUNIQUE (original_sha256)\n)'))
    op.execute(sa.text('CREATE INDEX ix_paid_task_photos_task_id ON paid_task_photos (task_id)'))


def downgrade() -> None:
    count = op.get_bind().execute(sa.text("SELECT count(*) FROM paid_tasks")).scalar()
    if count:
        raise RuntimeError("Cannot remove paid tasks while task records exist")
    op.drop_table("paid_task_photos")
    op.drop_table("paid_task_events")
    op.drop_table("paid_tasks")
    op.drop_table("paid_task_workers")
    op.drop_table("paid_task_participants")
