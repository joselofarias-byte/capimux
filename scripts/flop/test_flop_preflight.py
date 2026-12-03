"""Pruebas locales con respuestas sintéticas.

Desde la raíz del repositorio: python3 scripts/flop/test_flop_preflight.py
"""

from contextlib import contextmanager
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch


PREFLIGHT = runpy.run_path(str(Path(__file__).with_name("flop-network-preflight.py")))
CHECK = PREFLIGHT["check_network"]
TESTNET = PREFLIGHT["NETWORKS"]["testnet"][1]
DEVNET = PREFLIGHT["NETWORKS"]["devnet"][1]
FAUCETS = PREFLIGHT["FAUCET_CHAIN_URLS"]
ACTIVATION = 448897
ACTIVATION_HASH = "0x" + "a" * 64
FINALIZED_HASH = "0x" + "b" * 64


class PreflightTests(unittest.TestCase):
    def check_testnet(
        self, *, profile_genesis=TESTNET, chain_genesis=TESTNET,
        height=ACTIVATION, block_hash=ACTIVATION_HASH, starter="1", funded=True
    ):
        requests = []
        responses = {
            "chain": {"network": "testnet", "genesisHash": profile_genesis},
            "limits": {
                "network": "testnet", "stale": False,
                "faucet": {
                    "status": "open", "funded": True, "dailyCap": {"remainingFlop": "100"},
                    "agent": {
                        "grantFlop": 1, "claimPath": PREFLIGHT["TESTNET_AGENT_CLAIM_PATH"],
                        "pools": {"ordinaryStarter": {"remainingFlop": starter},
                                  "refill": {"remainingFlop": "50"}},
                    },
                },
            },
            "health": {
                "ready": funded,
                "dependencies": {
                    "funding": {"ok": funded},
                    "indexer": {"ok": True, "details": {"binding": {"genesis": TESTNET}}},
                },
            },
        }

        def request_json(url):
            route = url.rsplit("/", 1)[-1]
            requests.append(route)
            return responses[route]

        @contextmanager
        def rpc_session(url):
            self.assertEqual(url, PREFLIGHT["NETWORKS"]["testnet"][0])
            requests.append("rpc")
            responses_by_call = {
                ("chain_getBlockHash", 0): chain_genesis,
                ("chain_getBlockHash", ACTIVATION): block_hash,
                ("chain_getFinalizedHead",): FINALIZED_HASH,
                ("chain_getHeader", FINALIZED_HASH): {"number": hex(height)},
            }

            def call(method, *params):
                return responses_by_call[(method,) + params]

            yield call

        with patch.dict(CHECK.__globals__, request_json=request_json, rpc_session=rpc_session):
            result = CHECK("testnet", FAUCETS["testnet"], ACTIVATION, False, ACTIVATION_HASH)
        return result, requests

    def test_pendiente_no_hace_lecturas(self):
        def unexpected(*args):
            self.fail(f"Una solicitud pendiente inició una lectura: {args}")

        with patch.dict(CHECK.__globals__, request_json=unexpected, rpc_session=unexpected):
            for network, url in FAUCETS.items():
                with self.subTest(network=network):
                    result = CHECK(network, url, ACTIVATION, True)
                    self.assertEqual(result, PREFLIGHT["PENDING_CLAIM_REASON"])

    def test_perfil_de_otra_red_bloquea_antes_del_rpc(self):
        result, requests = self.check_testnet(profile_genesis=DEVNET)
        self.assertIn("génesis esperados", result)
        self.assertEqual(requests, ["chain"])

    def test_rpc_de_otra_red_bloquea_antes_de_ver_cupos(self):
        result, requests = self.check_testnet(chain_genesis=DEVNET)
        self.assertIn("RPC no coincide", result)
        self.assertEqual(requests, ["chain", "rpc"])

    def test_activacion_exige_finalizacion_y_hash_canonico(self):
        for changes, why in (
            ({"height": ACTIVATION - 1}, "aún no está finalizado"),
            ({"block_hash": "0x" + "c" * 64}, "hash de activación"),
        ):
            with self.subTest(changes=changes):
                result, requests = self.check_testnet(**changes)
                self.assertIn(why, result)
                self.assertEqual(requests, ["chain", "rpc"])

    def test_cupo_global_no_reemplaza_cupo_inicial(self):
        result, requests = self.check_testnet(starter="0.9")
        self.assertIn("cupo inicial ordinario no cubre", result)
        self.assertEqual(requests, ["chain", "rpc", "limits"])

    def test_salud_de_financiacion_bloquea_con_cupo(self):
        result, requests = self.check_testnet(funded=False)
        self.assertIn("dependencia de financiación", result)
        self.assertEqual(requests, ["chain", "rpc", "limits", "health"])

    def test_red_finalizada_con_cupo_y_salud(self):
        self.assertEqual(
            self.check_testnet(), (None, ["chain", "rpc", "limits", "health"])
        )


if __name__ == "__main__":
    unittest.main()
