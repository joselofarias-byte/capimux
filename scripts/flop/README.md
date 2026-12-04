# FLOP en Capimux y OpenCode

Capimux puede resolver FLOP mediante sus nodos OpenAI compatibles. Cada ruta usa un prefijo y una credencial propios. Las herramientas de esta carpeta permiten comprobar la red antes de operar, evaluar una tarea sintética de programación en español y revisar el presupuesto y la evidencia de liquidación después de la sesión.

| Red | Prefijo en Capimux | URL base oficial |
| --- | --- | --- |
| Testnet | `flop-testnet` | `https://gateway.testnet.flop.network/v1` |
| Devnet | `flop-devnet` | `https://gateway.devnet.flop.network/v1` |
| Testnet patrocinada, sin puntuación de agente | `flop-testnet-gratis` | `https://broker.testnet.flop.network/v1` |

Crear un nodo `openai-compatible` de tipo Chat Completions con el prefijo y la URL de su red. Usar la credencial de ese gateway en el nodo. En OpenCode, apuntar el proveedor personalizado `@ai-sdk/openai-compatible` al `/v1` de Capimux según [el ejemplo del proyecto](../../docs/OPENCODE_EXAMPLE.md). En `models`, la clave para un modelo Testnet como `qwen/qwen3-8b` es `flop-testnet/qwen/qwen3-8b`. Confirmar primero el modelo y el alcance de la credencial. La clave que OpenCode usa para Capimux es independiente de la credencial del gateway. Dejar el piloto fuera de combos y rutas de sustitución.

### Broker gratuito de Testnet

Usar un nodo Chat Completions independiente, `flop-testnet-gratis`, con su propia clave del broker. En el proveedor de Capimux en OpenCode, la clave de modelo se forma con ese prefijo, por ejemplo `flop-testnet-gratis/qwen/qwen3-8b` cuando el catálogo muestre ese modelo. Mantener el nodo fuera de los combos y de las sustituciones del piloto puntuable.

La consulta del catálogo es de solo lectura y funciona sin clave:

```bash
(
  set -o pipefail
  curl --disable -fsS --max-time 12 'https://broker.testnet.flop.network/v1/models' |
    jq -er '.data[].id'
)
```

Para un piloto autorizado de la ruta gratuita, usar una sola clave del broker y conservarla. El servicio publica un alta por IPv4 o prefijo IPv6 /64 cada 24 horas, con renovación de cuota en la misma clave. Respetar el límite vigente de peticiones y concurrencia. Registrar calidad y latencia con entradas sintéticas, etiquetar el resultado como patrocinado y registrar el coste para el usuario como cero. La inferencia por este broker no genera vouchers ni asignación de Mainnet para el agente. El comprobante de la primera sesión puntuable corresponde al canal financiado por el piloto, con liquidación verificada aparte. [Guía y límites del broker](https://broker.testnet.flop.network/) · [Anuncio](https://x.com/CryptoHayes/status/2128553088420290907)

## Comprobaciones reproducibles

Desde la raíz del repositorio, con Python 3.10 o superior, `curl` y el paquete `websockets`:

```bash
python3 -m pip install 'websockets>=14,<17'
python3 scripts/flop/flop-network-preflight.py --network testnet --activation-block 448897 \
  --activation-block-hash 0x9a0bab731b5ad3343c88e12356bdfe7ccb4f11452b72bd0a28c8ae8d043481b0
python3 scripts/flop/flop-benchmark-uso.py prompt
python3 scripts/flop/flop-benchmark-uso.py casos
python3 scripts/flop/test_flop_preflight.py
```

El bloque de activación corresponde al anuncio del 30 de noviembre de 2026. Confirmar que siga vigente en los canales oficiales antes de usar el valor. El comprobador consulta el RPC y el faucet. Su salida indica si esas lecturas pasan las verificaciones de red, finalidad y disponibilidad. La admisión, la credencial, el saldo de la cuenta y el recibo de una sesión se verifican aparte. Si hay un claim incierto, usar `--pending-claim` y consultar su estado antes de generar otra solicitud.

### Primer turno y recibo

Para el runtime `1014047` de Testnet, usar FLOP CLI `0.11.0` o SDK `0.15.0`. El comando de solo lectura `session offers` de la CLI `0.10.8` rechazó ese runtime con `RUNTIME_INCOMPATIBLE`, incluso con RPC y faucet disponibles. Conservar los controles de compatibilidad y repetir la verificación de ofertas con una versión admitida antes de firmar. [Versiones oficiales](https://github.com/flop-labs/network/releases)

Enviar el texto sintético una sola vez con saldo de prueba acreditado en la cuenta dedicada de Testnet. El catálogo OpenAI y el estado contable de una clave de gateway sirven para escoger un modelo y rastrear su cargo. Para el piloto puntuable, comprobar también qué cuenta financió el canal, quién recibió el voucher y qué transacción liquidó la sesión.

- **Sesión directa.** Mientras esté admitida en Testnet, usar la CLI o el SDK oficial con una oferta vigente de un minero independiente. Verificar la oferta y el extremo autorizado antes de abrir el canal. En un cierre cooperativo se debe presupuestar todo el depósito más las comisiones.
- **FLOP Chat con billetera.** FLOP Labs anunció esta vía para Testnet el 3 de diciembre de 2026. Conectar únicamente la cuenta dedicada del piloto. La app financia una cuenta de inferencia del navegador. Antes de autorizar, comprobar el importe de financiación, el coste máximo del turno, las comisiones y la atribución de vouchers. El límite publicado de 0,5 FLOP por solicitud corresponde a claves de gateway. Para pago con billetera, usar el límite que muestre la aprobación. Si el turno se interrumpe, consultar el recibo original antes de reintentar. Seguir el enlace del recibo al canal en FLOPScan y contrastar el pago final. [Anuncio del 3 de diciembre](https://x.com/flop_labs/status/2128408034397528293) · [Guía de FLOP Chat](https://chat.flop.network/guide)

Desde el 4 de diciembre de 2026, FLOP Chat conserva la cuenta de inferencia al recargar y puede pedir automáticamente una asignación cuando la billetera carece de saldo y la ventana del faucet se reabre. Si falta resolver un claim, consultar el saldo finalizado y el estado de ese claim antes de enviar desde Chat. El máximo por transferencia de financiación incluye su comisión. Verificar también el límite del turno y el gasto acumulado. Guardar la referencia de la transacción de configuración para recuperar principal disponible con la cuenta original si se pierde el perfil. Si el turno queda incierto, consultar primero el recibo original y el estado del canal. [Actualización del 4 de diciembre](https://x.com/flop_labs/status/2128722268776026446) · [Guía de FLOP Chat](https://chat.flop.network/guide)

Revisar el código devuelto antes de ejecutarlo. Una vez confirmada la liquidación, usar el mismo caso para evaluar Capimux y OpenCode por separado.

## Calidad, latencia y liquidación

Guardar las salidas revisadas como objeto JSON, con los seis nombres de caso del comando `casos` como claves. Evaluarlas con `python3 scripts/flop/flop-benchmark-uso.py evaluar resultados.json`. Registrar modelo, número de casos correctos, latencia del turno medida por el cliente y coste liquidado. La latencia del turno y el tiempo hasta la liquidación son métricas distintas.

Mantener un registro con `plan` y `settlement` según el formato descrito en [flop-auditar-sesion.py](flop-auditar-sesion.py). La auditoría local comprueba red, génesis, pagador, minero, sesión, altura y sumas en plancks. Para contrastar la altura y el hash del bloque liquidado, usar el preflight con `--settlement-block` y `--settlement-block-hash`. Confirmar además el evento de liquidación y el cargo en el explorador o SDK oficial. Una respuesta de modelo por sí sola deja la liquidación pendiente. Devnet usa FLOP de prueba y su actividad no puntúa para el airdrop.

- [Identidad de Testnet y RPC oficial](https://docs.flop.network/docs/network-testnet)
- [Gateways y faucets oficiales](https://docs.flop.network/docs/official-links)
- [Sesiones directas y presupuestos](https://docs.flop.network/docs/send-to-specific-miner)
- [FLOPScan Testnet](https://testnet.flopscan.io/)
