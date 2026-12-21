"""Router de transferencias (caso de uso crítico).

# [SOLID - D] El router no instancia repositorios ni estrategias: solo pide
# TransferenciaService mediante Depends(). El composition root decide.
"""

from __future__ import annotations

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode
from fastapi import APIRouter, Depends, status

from app.application.transferencia_service import TransferenciaService
from app.domain.entities import ComandoTransferencia, UsuarioAutenticado
from app.presentation.dependencies import get_current_user, get_transferencia_service
from app.presentation.schemas import ComprobanteResponse, TransferenciaRequest

router = APIRouter(prefix="/api/v1/transferencias", tags=["Transferencias"])
tracer = trace.get_tracer("fintech.presentation.transferencias")

TIPOS_RESPUESTA = {
    400: {"description": "Saldo insuficiente o moneda incompatible"},
    401: {"description": "No autenticado"},
    404: {"description": "Cuenta destino no encontrada"},
    422: {"description": "Misma cuenta, monto inválido o formato inválido"},
    500: {"description": "Fallo simulado de destino (demostración ROLLBACK)"},
}


@router.post(
    "",
    response_model=ComprobanteResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Transferir entre cuentas (transacción ACID)",
    responses=TIPOS_RESPUESTA,
)
def transferir(
    payload: TransferenciaRequest,
    # [AUTENTICACIÓN] El router exige un usuario válido antes de ejecutar.
    usuario: UsuarioAutenticado = Depends(get_current_user),
    # [SOLID - D] Pide el servicio por inyección; no instancia nada aquí.
    servicio: TransferenciaService = Depends(get_transferencia_service),
) -> ComprobanteResponse:
    comando = ComandoTransferencia(
        username=usuario.username,
        cuenta_destino=payload.cuenta_destino,
        monto=payload.monto,
        descripcion=payload.descripcion,
        simular_fallo_destino=payload.simular_fallo_destino,
    )

    # [TELEMETRÍA] Span de negocio: visible en Tempo junto a los spans HTTP/SQL.
    with tracer.start_as_current_span("transferencia.ejecutar") as span:
        span.set_attribute("enduser.id", usuario.username)
        span.set_attribute("transferencia.cuenta_destino", payload.cuenta_destino)
        span.set_attribute("transferencia.monto", str(payload.monto))
        span.set_attribute("transferencia.simular_fallo", payload.simular_fallo_destino)
        try:
            comprobante = servicio.transferir(comando)
        except Exception as exc:
            # [TELEMETRÍA] La excepción queda registrada en el span (estado ERROR).
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            raise
        span.set_attribute("transferencia.folio", comprobante["folio"])
        span.set_attribute("transferencia.comision", str(comprobante["comision"]))

    return ComprobanteResponse.model_validate(comprobante)
