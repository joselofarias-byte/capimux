#!/usr/bin/env python3
"""Banco local de normalización de uso para Capimux/OpenCode.

Generar el mensaje sintético: python flop-benchmark-uso.py prompt
Ver las entradas y salidas esperadas: python flop-benchmark-uso.py casos
Evaluar salidas ya obtenidas: python flop-benchmark-uso.py evaluar resultados.json

resultados.json debe ser un objeto con los nombres de caso como claves y las
salidas calculadas como valores. Revisar el código de la primera inferencia
antes de ejecutarlo. Este banco carga solo JSON y no ejecuta código del modelo.
Mide exactitud funcional. Latencia, coste y liquidación se registran por
separado con datos observados de la sesión real.
"""

import argparse
import json
from pathlib import Path


CASES = {
    "uso_ausente": ({"id": "demo"}, None),
    "uso_nulo": ({"usage": None}, None),
    "chat_completions": (
        {"usage": {"prompt_tokens": 8, "completion_tokens": 3, "total_tokens": 11}},
        {"input_tokens": 8, "output_tokens": 3, "total_tokens": 11},
    ),
    "responses": (
        {"usage": {"input_tokens": 7, "output_tokens": 2}},
        {"input_tokens": 7, "output_tokens": 2, "total_tokens": 9},
    ),
    "total_cero": (
        {"usage": {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}},
        {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
    ),
    "solo_total": (
        {"usage": {"total_tokens": 0}},
        {"input_tokens": None, "output_tokens": None, "total_tokens": 0},
    ),
}


def make_prompt():
    inputs = {name: payload for name, (payload, _) in CASES.items()}
    return (
        "Escribí una función Python `normalizar_uso(respuesta)` para Capimux. "
        "Devolvé None si `usage` falta o es nulo. Si `usage` está presente, "
        "devolvé un diccionario con `input_tokens`, `output_tokens` y `total_tokens`. "
        "Aceptá los nombres `prompt_tokens` y `completion_tokens` de Chat Completions "
        "y los nombres `input_tokens` y `output_tokens` de Responses. "
        "Conservá el cero explícito. Usá None para un componente desconocido y "
        "calculá el total ausente solo si están ambos componentes. "
        "Entregá la función y pruebas con assert, sin bibliotecas externas. "
        "Entradas sintéticas para cubrir:\n" + json.dumps(inputs, ensure_ascii=False, indent=2)
    )


def evaluate(outputs):
    if not isinstance(outputs, dict):
        raise ValueError("El archivo de resultados debe contener un objeto JSON.")

    results = {}
    for name, (_, expected) in CASES.items():
        if name not in outputs:
            results[name] = "faltante"
            continue
        # JSON comparison keeps booleans and floating-point numbers distinct from integers.
        actual_json = json.dumps(outputs[name], sort_keys=True)
        expected_json = json.dumps(expected, sort_keys=True)
        results[name] = "correcto" if actual_json == expected_json else "incorrecto"

    unexpected = sorted(outputs.keys() - CASES.keys())
    return {"correctos": sum(status == "correcto" for status in results.values()),
            "total": len(CASES), "casos": results, "inesperados": unexpected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("accion", choices=("prompt", "casos", "evaluar"))
    parser.add_argument("resultados", nargs="?", type=Path)
    args = parser.parse_args()
    if args.accion == "evaluar" and args.resultados is None:
        parser.error("evaluar requiere el archivo de resultados")
    if args.accion != "evaluar" and args.resultados is not None:
        parser.error("el archivo de resultados solo se usa con evaluar")

    if args.accion == "prompt":
        print(make_prompt())
        return 0
    if args.accion == "casos":
        cases = {name: {"entrada": payload, "esperado": expected}
                 for name, (payload, expected) in CASES.items()}
        print(json.dumps(cases, ensure_ascii=False, indent=2))
        return 0

    try:
        score = evaluate(json.loads(args.resultados.read_text(encoding="utf-8")))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(score, ensure_ascii=False, indent=2))
    return int(score["correctos"] != score["total"] or bool(score["inesperados"]))


if __name__ == "__main__":
    raise SystemExit(main())
