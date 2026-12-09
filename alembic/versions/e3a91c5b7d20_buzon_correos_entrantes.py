"""buzón: correos entrantes

Revision ID: e3a91c5b7d20
Revises: c4d2e8a1f730
Create Date: 2026-12-09 18:00:00

Tabla nueva `correos_entrantes`: correos externos que llegan al buzón de la clínica.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e3a91c5b7d20"
down_revision: Union[str, Sequence[str], None] = "c4d2e8a1f730"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "correos_entrantes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("mensaje_id", sa.String(), nullable=True, unique=True),
        sa.Column("remitente_email", sa.String(), nullable=False, index=True),
        sa.Column("remitente_nombre", sa.String(), nullable=True),
        sa.Column("asunto", sa.String(), nullable=True),
        sa.Column("cuerpo", sa.Text(), nullable=False),
        sa.Column("recibido_en", sa.String(), nullable=False, index=True),
        sa.Column("idioma", sa.String(), nullable=True),
        sa.Column("categoria", sa.String(), nullable=False, server_default="otro"),
        sa.Column("estado", sa.String(), nullable=False, server_default="nuevo"),
        sa.Column("paciente_id", sa.Integer(), sa.ForeignKey("pacientes.id"), nullable=True, index=True),
        sa.Column("traduccion", sa.Text(), nullable=True),
        sa.Column("resumen", sa.Text(), nullable=True),
        sa.Column("propuesta", sa.Text(), nullable=True),
        sa.Column("borrador", sa.Text(), nullable=True),
        sa.Column("analizado_en", sa.String(), nullable=True),
        sa.Column("respuesta", sa.Text(), nullable=True),
        sa.Column("respondido_en", sa.String(), nullable=True),
        sa.Column("respondido_por", sa.Integer(), sa.ForeignKey("usuarios.id"), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("correos_entrantes")
