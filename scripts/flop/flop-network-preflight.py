#!/usr/bin/env python3
"""Comprobador de solo lectura de FLOP y de bloques de liquidación."""

import argparse
from contextlib import contextmanager
from decimal import Decimal
import json
import re
import subprocess
import sys
from urllib.parse import urljoin


NETWORKS = {
    "testnet": (
        "wss://testnet.flop.network/",
        "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800",
    ),
    "devnet": (
        "wss://rpc.devnet.flop.network/",
        "0x99c172c095340ace980631f9123544c6bebd4839f3437e463533422d8be2d631",
    ),
}
FAUCET_CHAIN_URLS = {
    "testnet": "https://faucet.flop.network/chain",
    "devnet": "https://faucet.devnet.flop.network/chain",
}
TESTNET_AGENT_CLAIM_PATH = "/v1/testnet/agent-claims"
PENDING_CLAIM_REASON = "Hay una solicitud previa pendiente de confirmación."
BLOCK_HASH = re.compile(r"0x[0-9a-fA-F]{64}")
FLOP_AMOUNT = re.compile(r"[0-9]{1,39}(?:\.[0-9]{1,18})?")


def request_json(url):
    result = subprocess.run(
        ["curl", "--disable", "--fail", "--silent", "--show-error", "--proto", "=https",
         "--max-time", "12", "--max-filesize", "1048576", "--header",
         "Accept: application/json", "--", url],
        capture_output=True, check=False,
    )
    if result.returncode:
        raise OSError(result.stderr.decode(errors="replace").strip())
    return json.loads(result.stdout)


@contextmanager
def rpc_session(url):
    try:
        from websockets.exceptions import WebSocketException
        from websockets.sync.client import connect
    except ImportError as error:
        raise OSError("El RPC WSS requiere el paquete websockets") from error
    try:
        with connect(url, open_timeout=15, close_timeout=1) as socket:
            request_id = 0

            def call(method, *params):
                nonlocal request_id
                request_id += 1
                socket.send(json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}))
                response = json.loads(socket.recv(timeout=10))
                if not isinstance(response, dict) or response.get("id") != request_id or "result" not in response:
                    raise ValueError(f"{method}: RPC sin resultado válido")
                return response["result"]

            yield call
    except WebSocketException as error:
        raise OSError(f"El RPC WSS devolvió un error: {error}") from error


def finalized_height(rpc):
    head = rpc("chain_getFinalizedHead")
    if not isinstance(head, str) or not BLOCK_HASH.fullmatch(head):
        raise ValueError("chain_getFinalizedHead: hash no válido")
    header = rpc("chain_getHeader", head)
    return int(header["number"], 16)


def check_settlement_block(network, height, block_hash):
    url, genesis = NETWORKS[network]
    with rpc_session(url) as rpc:
        if rpc("chain_getBlockHash", 0) != genesis:
            return "El RPC no coincide con el génesis esperado."
        if finalized_height(rpc) < height:
            return "La altura indicada aún no está finalizada."
        canonical_hash = rpc("chain_getBlockHash", height)
    if not isinstance(canonical_hash, str) or canonical_hash.lower() != block_hash.lower():
        return "El hash registrado no coincide con el bloque canónico a esa altura."
    return None


def funding_prerequisite(network, faucet, activation, pending):
    expected = NETWORKS[network][1]
    if pending:
        return PENDING_CLAIM_REASON
    if faucet.get("network") != network or faucet.get("genesisHash") != expected:
        return "El faucet no coincide con la red y el génesis esperados."
    if network == "testnet" and (activation is None or activation <= 0):
        return "Falta el bloque de activación publicado por FLOP Labs."
    return None


def claim_blocker(network, genesis, faucet, activation=None, height=None, pending=False):
    prerequisite = funding_prerequisite(network, faucet, activation, pending)
    if prerequisite:
        return prerequisite
    if genesis != NETWORKS[network][1]:
        return "El RPC no coincide con el génesis esperado."
    if network == "testnet" and (height is None or height < activation):
        return "El bloque de activación aún no está finalizado."
    return None


def faucet_limit_blocker(network, limits):
    if limits.get("network") != network or limits.get("stale") is not False:
        return "Los límites del faucet no confirman datos vigentes de la red esperada."
    faucet = limits["faucet"]
    if faucet.get("status") != "open":
        return f"El faucet no está abierto: {faucet.get('status') or 'estado desconocido'}."
    if network != "testnet":
        return None
    agent = faucet.get("agent", {})
    if agent.get("claimPath") != TESTNET_AGENT_CLAIM_PATH:
        return "El faucet no anuncia la ruta oficial para agentes de Testnet."
    if faucet.get("funded") is not True:
        return "El faucet no confirma fondos para otorgar el saldo de prueba."
    grant = agent.get("grantFlop")
    remaining = faucet.get("dailyCap", {}).get("remainingFlop")
    if type(grant) is not int or grant <= 0:
        return "El faucet no confirma un monto inicial positivo para agentes."
    if not isinstance(remaining, str) or not FLOP_AMOUNT.fullmatch(remaining):
        return "El faucet no confirma el cupo global restante."
    if Decimal(remaining) < grant:
        return "El cupo global restante no cubre un primer otorgamiento a un agente."
    if "pools" in agent:
        starter_remaining = agent["pools"].get("ordinaryStarter", {}).get("remainingFlop")
        if not isinstance(starter_remaining, str) or not FLOP_AMOUNT.fullmatch(starter_remaining):
            return "El faucet no confirma el cupo inicial ordinario restante."
        if Decimal(starter_remaining) < grant:
            return "El cupo inicial ordinario no cubre un primer otorgamiento a un agente."
    return None


def faucet_health_blocker(health, expected_genesis):
    dependencies = health.get("dependencies", {})
    indexer = dependencies.get("indexer", {})
    if indexer.get("ok") is not True:
        return "El indexador del faucet no confirma que pueda tramitar solicitudes."
    binding = indexer.get("details", {}).get("binding", {})
    if binding.get("genesis") != expected_genesis:
        return "El indexador del faucet no confirma el génesis esperado."
    if dependencies.get("funding", {}).get("ok") is False:
        return "La dependencia de financiación del faucet no está disponible."
    if health.get("ready") is not True:
        return "El faucet no está listo para tramitar solicitudes."
    return None


def check_network(network, faucet_chain_url, activation, pending, activation_hash=None):
    if pending:
        return PENDING_CLAIM_REASON
    faucet = request_json(faucet_chain_url)
    prerequisite = funding_prerequisite(network, faucet, activation, pending)
    if prerequisite:
        return prerequisite

    url, expected = NETWORKS[network]
    with rpc_session(url) as rpc:
        genesis = rpc("chain_getBlockHash", 0)
        height = None
        if network == "testnet" and genesis == expected:
            height = finalized_height(rpc)
        blocker = claim_blocker(network, genesis, faucet, activation, height)
        if blocker:
            return blocker
        if activation_hash is not None:
            canonical_hash = rpc("chain_getBlockHash", activation)
            if not isinstance(canonical_hash, str) or canonical_hash.lower() != activation_hash.lower():
                return "El bloque puntuable finalizado no coincide con el hash de activación esperado."
    limits = request_json(urljoin(faucet_chain_url, "limits"))
    blocker = faucet_limit_blocker(network, limits)
    if blocker or network != "testnet":
        return blocker
    health = request_json(urljoin(faucet_chain_url, "health"))
    return faucet_health_blocker(health, expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--network", choices=NETWORKS, default="testnet")
    parser.add_argument("--faucet-chain-url", help="URL oficial alternativa del perfil de red del faucet")
    parser.add_argument("--activation-block", type=int, help="Bloque confirmado en el anuncio oficial")
    parser.add_argument("--activation-block-hash", help="Hash esperado del bloque puntuable en Testnet")
    parser.add_argument("--pending-claim", action="store_true")
    parser.add_argument("--settlement-block", type=int, help="Altura del bloque que figura en el recibo")
    parser.add_argument("--settlement-block-hash", help="Hash del bloque que figura en el recibo")
    args = parser.parse_args()
    if args.activation_block_hash is not None and (
        args.network != "testnet" or args.activation_block is None or args.activation_block <= 0
        or not BLOCK_HASH.fullmatch(args.activation_block_hash)
    ):
        parser.error("El hash de activación requiere Testnet y una altura de activación positiva")

    if args.settlement_block is not None or args.settlement_block_hash is not None:
        if (args.settlement_block is None or args.settlement_block <= 0
                or not BLOCK_HASH.fullmatch(args.settlement_block_hash or "")):
            parser.error("Indica una altura positiva y un hash de bloque válido")
        if args.faucet_chain_url is not None or args.pending_claim or args.activation_block is not None:
            parser.error("La verificación de bloque solo admite opciones de red y del recibo")
        try:
            blocker = check_settlement_block(args.network, args.settlement_block, args.settlement_block_hash)
        except (OSError, ValueError, TypeError, AttributeError, KeyError) as error:
            blocker = f"No pude confirmar el bloque en el RPC: {error}"
        print(json.dumps({"network": args.network, "block_height": args.settlement_block,
                          "canonical_finalized_block_verified": blocker is None,
                          "reason": blocker}, ensure_ascii=False))
        return 1 if blocker else 0

    try:
        faucet_chain_url = args.faucet_chain_url or FAUCET_CHAIN_URLS[args.network]
        blocker = check_network(args.network, faucet_chain_url, args.activation_block, args.pending_claim,
                                args.activation_block_hash)
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as error:
        blocker = f"No pude confirmar el estado de la red: {error}"

    print(json.dumps({"network": args.network, "network_checks_passed": blocker is None,
                      "reason": blocker}, ensure_ascii=False))
    return 1 if blocker else 0


if __name__ == "__main__":
    sys.exit(main())
