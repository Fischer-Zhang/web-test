"""add login throttle and access-token revocation columns to app_users

Revision ID: e0eb00345dda
Revises: 61d1602877c7
Create Date: 2026-12-22 09:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e0eb00345dda'
down_revision: Union[str, None] = '61d1602877c7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Login throttling (app/api/routes/auth.py login()): counts consecutive
    # failed password attempts per account and locks the account out for a
    # while once too many pile up, instead of allowing unlimited guesses.
    op.add_column(
        'app_users',
        sa.Column('failed_login_attempts', sa.Integer(), server_default='0', nullable=False),
    )
    op.add_column('app_users', sa.Column('locked_until', sa.DateTime(), nullable=True))
    # Access-token revocation (app/api/deps.py get_current_user()): every
    # access token carries the user's session_version at the moment it was
    # issued, and is only accepted while that still equals the column's
    # current value. Logout and the admin "強制登出" action bump it, so every
    # token handed out before then stops working immediately instead of only
    # once the (stateless) JWT naturally expires. Existing rows start at 0,
    # which is also what a token issued before this migration is treated as
    # carrying, so nobody is logged out by deploying it.
    op.add_column(
        'app_users',
        sa.Column('session_version', sa.Integer(), server_default='0', nullable=False),
    )


def downgrade() -> None:
    op.drop_column('app_users', 'session_version')
    op.drop_column('app_users', 'locked_until')
    op.drop_column('app_users', 'failed_login_attempts')
