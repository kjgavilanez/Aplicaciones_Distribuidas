# Prueba los tres escenarios de observabilidad (Linux / macOS / Git Bash / WSL).
# Uso: bash scripts/probar-escenarios.sh
set -u

BASE_URL="${BASE_URL:-http://localhost:8000/pedidos}"

echo "======================================================"
echo " 1) ESCENARIO EXITOSO (INFO, HTTP 200)"
echo "======================================================"
curl -sS -X POST "$BASE_URL" \
  -H "Content-Type: application/json" \
  -d '{"cliente_id":"CLI-001","monto":149.99,"escenario":"exitoso","descripcion":"Compra de prueba"}'
echo
sleep 1

echo "======================================================"
echo " 2) ESCENARIO LATENCIA (WARNING, ~2.5-3 s)"
echo "======================================================"
curl -sS -X POST "$BASE_URL" \
  -H "Content-Type: application/json" \
  -d '{"cliente_id":"CLI-002","monto":89.50,"escenario":"latencia"}'
echo
sleep 1

echo "======================================================"
echo " 3) ESCENARIO ERROR (ERROR, HTTP 402)"
echo "======================================================"
curl -sS -i -X POST "$BASE_URL" \
  -H "Content-Type: application/json" \
  -d '{"cliente_id":"CLI-003","monto":500.00,"escenario":"error"}'
echo
echo
echo "Listo. Espera 15-20 s y revisa Grafana en http://localhost:3000"
