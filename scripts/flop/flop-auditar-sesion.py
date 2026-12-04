#!/usr/bin/env python3
"""Comprueba la consistencia local del registro de una sesión FLOP.

Uso: python3 flop-auditar-sesion.py registro.json

El JSON usa un formato local, no el formato de un endpoint FLOP:

  plan: network, genesis, session_id, payer, miner, budget_planck
        y activation_block para Testnet. cost_caps (opcional):
        compute_planck y fee_planck son los máximos previstos para cada rubro.
  settlement: network, genesis, session_id, payer, miner, finalized,
              session_block, block_height, block_hash, tx_hash, compute_planck,
              fee_planck. session_block es el bloque de apertura de la sesión;
              block_height es el bloque de liquidación.

Importes: cadenas decimales en plancks, incluidos "0" para las comisiones
si la evidencia las confirma en cero. Completar settlement desde una lectura
independiente del RPC o explorador oficial. El programa no contacta servicios,
no compra inferencia y no certifica la autenticidad de la evidencia de entrada.
"""

import argparse
import json
from pathlib import Path
import re


GENESIS = {
    "testnet": "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800",
    "devnet": "0x99c172c095340ace980631f9123544c6bebd4839f3437e463533422d8be2d631",
}
HASH = re.compile(r"0x[0-9a-fA-F]{64}")
PLANCK = re.compile(r"0|[1-9][0-9]{0,38}")
BINDING = ("network", "session_id", "payer", "miner")


def text_field(data, field):
    value = data.get(field)
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValueError(f"{field}: falta un identificador válido")
    return value


def plancks(data, field):
    value = text_field(data, field)
    if not PLANCK.fullmatch(value) or int(value) >= 2**128:
        raise ValueError(f"{field}: se requiere un entero decimal válido en plancks")
    return int(value)


def height(data, field):
    value = data.get(field)
    if type(value) is not int or value <= 0:
        raise ValueError(f"{field}: se requiere un bloque positivo")
    return value


def bind_plan(plan):
    binding = {field: text_field(plan, field) for field in BINDING}
    network = binding["network"]
    expected = GENESIS.get(network)
    if expected is None or text_field(plan, "genesis").lower() != expected:
        raise ValueError("La red o el génesis del plan no coincide con FLOP de prueba")
    if binding["payer"] == binding["miner"]:
        raise ValueError("El pagador y el minero deben ser cuentas distintas")
    return binding | {"genesis": expected}


def audit(record):
    plan = record["plan"]
    binding = bind_plan(plan)
    budget = plancks(plan, "budget_planck")
    if not budget:
        raise ValueError("El presupuesto debe ser positivo")
    # Un registro anterior solo declara el presupuesto total.
    compute_cap = fee_cap = budget
    if "cost_caps" in plan:
        caps = plan["cost_caps"]
        compute_cap = plancks(caps, "compute_planck")
        fee_cap = plancks(caps, "fee_planck")
        if not compute_cap or compute_cap + fee_cap > budget:
            raise ValueError("Los límites de cómputo y comisiones deben caber en el presupuesto")
    activation = height(plan, "activation_block") if binding["network"] == "testnet" else 0
    evidence = record.get("settlement")
    if evidence is None:
        return {"status": "pendiente", "session_id": binding["session_id"]}

    for field, expected in binding.items():
        actual = text_field(evidence, field)
        if (actual.lower() if field == "genesis" else actual) != expected:
            raise ValueError(f"La evidencia no corresponde al plan: {field}")
    if evidence.get("finalized") is not True:
        return {"status": "pendiente", "session_id": binding["session_id"]}
    session_block = height(evidence, "session_block")
    block = height(evidence, "block_height")
    if session_block < activation or block < session_block:
        raise ValueError("La apertura y la liquidación deben ocurrir en orden desde la activación")
    hashes = {field: text_field(evidence, field) for field in ("block_hash", "tx_hash")}
    if any(not HASH.fullmatch(value) for value in hashes.values()):
        raise ValueError("El hash del bloque o de la transacción no es válido")
    compute = plancks(evidence, "compute_planck")
    fee = plancks(evidence, "fee_planck")
    total = compute + fee
    if not compute or total > budget:
        raise ValueError("El cómputo debe ser positivo y el costo total debe caber en el presupuesto")
    if compute > compute_cap or fee > fee_cap:
        raise ValueError("El costo liquidado supera el límite de cómputo o de comisiones")

    return {"status": "evidencia_consistente", "network": binding["network"],
            "session_id": binding["session_id"], "session_block": session_block, "block_height": block,
            "total_planck": str(total), **hashes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registro", type=Path)
    args = parser.parse_args()
    try:
        result = audit(json.loads(args.registro.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as error:
        print(json.dumps({"status": "rechazado", "reason": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "evidencia_consistente" else 1


if __name__ == "__main__":
    raise SystemExit(main())
