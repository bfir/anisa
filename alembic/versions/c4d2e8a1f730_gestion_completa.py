"""gestión completa: consultas, fianzas, facturas, informes, medicación y videoconsultas

Revision ID: c4d2e8a1f730
Revises: 915b117f6696
Create Date: 2026-12-09 12:00:00

Qué hace:
- pacientes: baja lógica (activo, fecha_baja) y notas.
- citas: duración y notas; el estado "programada" pasa a llamarse "confirmada" (los estados
  ahora son pendiente / confirmada / cancelada / completada).
- auditoria: columna origen ("asistente" o "interfaz"); los registros anteriores eran todos
  del asistente.
- tablas nuevas: consultas, fianzas, facturas + factura_lineas, informes, medicaciones y
  videoconsultas.
- copia cada fila de la tabla antigua `pagos` como una factura de una línea (número F-MIG-xxxxx).
  La tabla `pagos` no se borra.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c4d2e8a1f730"
down_revision: Union[str, Sequence[str], None] = "915b117f6696"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _fk_paciente():
    return sa.Column("paciente_id", sa.Integer(), sa.ForeignKey("pacientes.id"), nullable=False, index=True)


def upgrade() -> None:
    op.add_column("pacientes", sa.Column("notas", sa.Text(), nullable=True))
    op.add_column("pacientes", sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("pacientes", sa.Column("fecha_baja", sa.String(), nullable=True))

    op.add_column("citas", sa.Column("duracion_min", sa.Integer(), nullable=False, server_default="30"))
    op.add_column("citas", sa.Column("notas", sa.Text(), nullable=True))
    op.execute("UPDATE citas SET estado = 'confirmada' WHERE estado = 'programada'")

    op.add_column("auditoria", sa.Column("origen", sa.String(), nullable=True))
    op.execute("UPDATE auditoria SET origen = 'asistente' WHERE origen IS NULL")

    op.create_table(
        "consultas",
        sa.Column("id", sa.Integer(), primary_key=True),
        _fk_paciente(),
        sa.Column("cita_id", sa.Integer(), sa.ForeignKey("citas.id"), nullable=True),
        sa.Column("fecha", sa.String(), nullable=False),
        sa.Column("motivo", sa.String(), nullable=False),
        sa.Column("especialista", sa.String(), nullable=False),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.Column("creado_por", sa.Integer(), sa.ForeignKey("usuarios.id"), nullable=True),
        sa.Column("creado_en", sa.String(), nullable=True),
    )
    op.create_table(
        "fianzas",
        sa.Column("id", sa.Integer(), primary_key=True),
        _fk_paciente(),
        sa.Column("concepto", sa.String(), nullable=False),
        sa.Column("importe", sa.Float(), nullable=False),
        sa.Column("fecha", sa.String(), nullable=False),
        sa.Column("estado", sa.String(), nullable=False),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.Column("creado_en", sa.String(), nullable=True),
    )
    facturas = op.create_table(
        "facturas",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("numero", sa.String(), unique=True),
        _fk_paciente(),
        sa.Column("fecha_emision", sa.String(), nullable=False),
        sa.Column("estado", sa.String(), nullable=False),
        sa.Column("fecha_pago", sa.String(), nullable=True),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.Column("creado_en", sa.String(), nullable=True),
    )
    lineas = op.create_table(
        "factura_lineas",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("factura_id", sa.Integer(), sa.ForeignKey("facturas.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("concepto", sa.String(), nullable=False),
        sa.Column("cantidad", sa.Integer(), nullable=False),
        sa.Column("precio_unitario", sa.Float(), nullable=False),
    )
    op.create_table(
        "informes",
        sa.Column("id", sa.Integer(), primary_key=True),
        _fk_paciente(),
        sa.Column("titulo", sa.String(), nullable=False),
        sa.Column("tipo", sa.String(), nullable=False),
        sa.Column("fecha", sa.String(), nullable=False),
        sa.Column("contenido", sa.Text(), nullable=False),
        sa.Column("resumen", sa.Text(), nullable=True),
        sa.Column("resumen_generado_en", sa.String(), nullable=True),
        sa.Column("creado_por", sa.Integer(), sa.ForeignKey("usuarios.id"), nullable=True),
        sa.Column("creado_en", sa.String(), nullable=True),
    )
    op.create_table(
        "medicaciones",
        sa.Column("id", sa.Integer(), primary_key=True),
        _fk_paciente(),
        sa.Column("nombre", sa.String(), nullable=False),
        sa.Column("dosis", sa.String(), nullable=False),
        sa.Column("frecuencia", sa.String(), nullable=False),
        sa.Column("via", sa.String(), nullable=True),
        sa.Column("fecha_inicio", sa.String(), nullable=False),
        sa.Column("fecha_fin", sa.String(), nullable=True),
        sa.Column("activa", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.Column("creado_en", sa.String(), nullable=True),
    )
    op.create_table(
        "videoconsultas",
        sa.Column("id", sa.Integer(), primary_key=True),
        _fk_paciente(),
        sa.Column("cita_id", sa.Integer(), sa.ForeignKey("citas.id"), nullable=False, index=True),
        sa.Column("medico", sa.String(), nullable=False),
        sa.Column("fecha", sa.String(), nullable=False),
        sa.Column("sala", sa.String(), nullable=False, unique=True),
        sa.Column("estado", sa.String(), nullable=False),
        sa.Column("creado_por", sa.Integer(), sa.ForeignKey("usuarios.id"), nullable=True),
        sa.Column("creado_en", sa.String(), nullable=True),
    )

    # Pagos antiguos → facturas de una línea. Se hace fila a fila (son pocas) para que funcione
    # igual en cualquier base de datos.
    conexion = op.get_bind()
    pagos = conexion.execute(sa.text(
        "SELECT id, paciente_id, concepto, importe, estado, fecha_emision FROM pagos WHERE paciente_id IS NOT NULL ORDER BY id"
    )).fetchall()
    for pago in pagos:
        fecha = pago.fecha_emision or "2026-01-01"
        resultado = conexion.execute(facturas.insert().values(
            numero=f"F-MIG-{pago.id:05d}", paciente_id=pago.paciente_id, fecha_emision=fecha,
            estado="pagada" if pago.estado == "pagado" else "pendiente",
            fecha_pago=fecha if pago.estado == "pagado" else None, creado_en=fecha,
        ))
        conexion.execute(lineas.insert().values(
            factura_id=resultado.inserted_primary_key[0], concepto=pago.concepto or "Servicio",
            cantidad=1, precio_unitario=pago.importe or 0,
        ))


def downgrade() -> None:
    for tabla in ("videoconsultas", "medicaciones", "informes", "factura_lineas", "facturas", "fianzas", "consultas"):
        op.drop_table(tabla)
    op.drop_column("auditoria", "origen")
    op.execute("UPDATE citas SET estado = 'programada' WHERE estado IN ('confirmada', 'pendiente')")
    op.drop_column("citas", "notas")
    op.drop_column("citas", "duracion_min")
    op.drop_column("pacientes", "fecha_baja")
    op.drop_column("pacientes", "activo")
    op.drop_column("pacientes", "notas")
