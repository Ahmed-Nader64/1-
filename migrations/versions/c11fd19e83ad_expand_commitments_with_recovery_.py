"""expand commitments with recovery protocol and evidence link

Revision ID: c11fd19e83ad
Revises: bd8c6c26256e
Create Date: 2026-12-11 13:07:46.515888

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'c11fd19e83ad'
down_revision = 'bd8c6c26256e'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'commitment_recoveries',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('commitment_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('what_happened', sa.Text(), nullable=False),
        sa.Column('obstacle_tag', sa.String(length=40), nullable=False),
        sa.Column('was_unrealistic', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('is_legitimate_exception', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('suggested_adjustment', sa.Text(), nullable=False),
        sa.Column('recovery_action', sa.String(length=280), nullable=False),
        sa.Column('adjusted_commitment_id', sa.Integer(), nullable=True),
        sa.Column('recovery_task_id', sa.Integer(), nullable=True),
        sa.Column('recovery_completed', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['adjusted_commitment_id'], ['personal_commitments.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['commitment_id'], ['personal_commitments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['recovery_task_id'], ['daily_tasks.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('commitment_id'),
    )
    with op.batch_alter_table('commitment_recoveries', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_commitment_recoveries_user_id'), ['user_id'], unique=False)

    with op.batch_alter_table('mastery_evidence', schema=None) as batch_op:
        batch_op.add_column(sa.Column('commitment_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            'fk_mastery_evidence_commitment_id',
            'personal_commitments',
            ['commitment_id'],
            ['id'],
            ondelete='SET NULL',
        )

    with op.batch_alter_table('personal_commitments', schema=None) as batch_op:
        batch_op.add_column(sa.Column('habit_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('task_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('renegotiated_from_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('description', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('minimum_effort', sa.String(length=240), nullable=True))
        batch_op.add_column(sa.Column('frequency', sa.String(length=24), server_default='one_time', nullable=False))
        batch_op.add_column(sa.Column('original_due_date', sa.Date(), server_default=sa.text('CURRENT_DATE'), nullable=False))
        batch_op.add_column(sa.Column('rescheduled_count', sa.SmallInteger(), server_default='0', nullable=False))
        batch_op.add_column(sa.Column('obstacle_tag', sa.String(length=40), nullable=True))
        batch_op.add_column(sa.Column('miss_reason', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('is_legitimate_exception', sa.Boolean(), server_default=sa.false(), nullable=False))
        batch_op.create_index(batch_op.f('ix_personal_commitments_habit_id'), ['habit_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_personal_commitments_task_id'), ['task_id'], unique=False)
        batch_op.create_foreign_key(
            'fk_personal_commitments_habit_id',
            'habits',
            ['habit_id'],
            ['id'],
            ondelete='SET NULL',
        )
        batch_op.create_foreign_key(
            'fk_personal_commitments_renegotiated_from_id',
            'personal_commitments',
            ['renegotiated_from_id'],
            ['id'],
            ondelete='SET NULL',
        )
        batch_op.create_foreign_key(
            'fk_personal_commitments_task_id',
            'daily_tasks',
            ['task_id'],
            ['id'],
            ondelete='SET NULL',
        )
        batch_op.drop_constraint('ck_personal_commitments_status', type_='check')
        batch_op.create_check_constraint(
            'ck_personal_commitments_status',
            "status IN ('active', 'fulfilled', 'missed', 'rescheduled', 'cancelled', 'excused')",
        )
        batch_op.create_check_constraint(
            'ck_personal_commitments_frequency',
            "frequency IN ('one_time', 'daily', 'weekly', 'custom')",
        )


def downgrade():
    with op.batch_alter_table('personal_commitments', schema=None) as batch_op:
        batch_op.drop_constraint('ck_personal_commitments_frequency', type_='check')
        batch_op.drop_constraint('ck_personal_commitments_status', type_='check')
        batch_op.create_check_constraint(
            'ck_personal_commitments_status',
            "status IN ('active', 'kept', 'renegotiated', 'broken')",
        )
        batch_op.drop_constraint('fk_personal_commitments_task_id', type_='foreignkey')
        batch_op.drop_constraint('fk_personal_commitments_renegotiated_from_id', type_='foreignkey')
        batch_op.drop_constraint('fk_personal_commitments_habit_id', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_personal_commitments_task_id'))
        batch_op.drop_index(batch_op.f('ix_personal_commitments_habit_id'))
        batch_op.drop_column('is_legitimate_exception')
        batch_op.drop_column('miss_reason')
        batch_op.drop_column('obstacle_tag')
        batch_op.drop_column('rescheduled_count')
        batch_op.drop_column('original_due_date')
        batch_op.drop_column('frequency')
        batch_op.drop_column('minimum_effort')
        batch_op.drop_column('description')
        batch_op.drop_column('renegotiated_from_id')
        batch_op.drop_column('task_id')
        batch_op.drop_column('habit_id')

    with op.batch_alter_table('mastery_evidence', schema=None) as batch_op:
        batch_op.drop_constraint('fk_mastery_evidence_commitment_id', type_='foreignkey')
        batch_op.drop_column('commitment_id')

    with op.batch_alter_table('commitment_recoveries', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_commitment_recoveries_user_id'))

    op.drop_table('commitment_recoveries')
