"""Testes do pipeline: hashes, endereços, curva e busca.

Vetores usados (todos públicos e verificáveis):
- RIPEMD-160 do paper Dobbertin/Bosselaers/Preneel.
- P(2) = 2G da secp256k1 (padrão SEC 2 v2).
- 1BgGZ9tcN4rm9KBzDn7KprQz87SZ26SAMH — endereço P2PKH de k=1.
- bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4 — exemplo do BIP 173.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from puzzle.ripemd160 import ripemd160
from puzzle.address import (
    hash160,
    p2pkh_address,
    p2wpkh_address,
    addresses_from_privkey,
)
from puzzle.secp256k1 import pubkey_point, pubkey_compressed, scalar_mult, point_add
from puzzle.search import Target, scan_units
from puzzle.workplan import split_range


class PipelineTest(unittest.TestCase):

    def test_ripemd160_vectors(self):
        # Vetores oficiais (Dobbertin/Bosselaers/Preneel; "" conforme Wikipédia)
        self.assertEqual(ripemd160(b"").hex(),
                         "9c1185a5c5e9fc54612808977ee8f548b2258d31")
        self.assertEqual(ripemd160(b"abc").hex(),
                         "8eb208f7e05d987a9b044a8e98c6b087f15a0bfc")
        self.assertEqual(ripemd160(b"message digest").hex(),
                         "5d0689ef49d2fae572b881b123a85ffa21595f36")
        self.assertEqual(
            ripemd160(b"The quick brown fox jumps over the lazy dog").hex(),
            "37f332f68db77bd9d7edd4969571ad671cf9dd3b")

    def test_hash160_k1(self):
        # hash160 da pubkey comprimida de k=1 (G)
        pub = pubkey_compressed(pubkey_point(1))
        self.assertEqual(hash160(pub).hex(),
                         "751e76e8199196d454941c45d1b3a323f1433bd6")

    def test_addresses_k1(self):
        self.assertEqual(p2pkh_address(pubkey_compressed(pubkey_point(1))),
                         "1BgGZ9tcN4rm9KBzDn7KprQz87SZ26SAMH")
        self.assertEqual(p2wpkh_address(pubkey_compressed(pubkey_point(1))),
                         "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4")

    def test_curve_vectors(self):
        # P(2) = 2G — vetores da secp256k1
        p2 = scalar_mult(2)
        self.assertEqual(
            p2[0],
            0xC6047F9441ED7D6D3045406E95C07CD85C778E4B8CEF3CA7ABAC09B95C709EE5)
        self.assertEqual(
            p2[1],
            0x1AE168FEA63DC339A3C58419466CEAEEF7F632653266D0E1236431A950CFE52A)
        # G + G == 2G — consistência da soma afim
        self.assertEqual(point_add(pubkey_point(1), pubkey_point(1)), p2)
        # 1000*G via double-and-add deve coincidir com somas sucessivas
        acc = None
        for _ in range(1000):
            acc = point_add(acc, pubkey_point(1))
        self.assertEqual(acc, scalar_mult(1000))

    def test_target_from_pubkey_hex(self):
        # pubkey comprimida de k=1000
        pub_hex = pubkey_compressed(pubkey_point(1000)).hex()
        target = Target.from_pubkey_hex(pub_hex)
        self.assertTrue(target.matches(1000, pubkey_point(1000)))
        self.assertFalse(target.matches(1001, pubkey_point(1001)))

    def test_search_finds_planted_key(self):
        # Planta uma chave conhecida em um range pequeno e varre até achar.
        planted = 7_777
        target = Target.from_pubkey_hex(
            pubkey_compressed(pubkey_point(planted)).hex())
        units = split_range(1, 10_000, 500)
        found, _stats = scan_units(units, target, workers=4)
        self.assertEqual(found, planted)

    def test_search_address_mode(self):
        # Modo endereço (hash160) também deve encontrar, não só modo pubkey.
        planted = 3_141
        info = addresses_from_privkey(planted)
        target = Target.from_hash160_hex(
            hash160(pubkey_compressed(pubkey_point(planted))).hex())
        units = split_range(1, 10_000, 777)
        found, _ = scan_units(units, target, workers=4)
        self.assertEqual(found, planted)
        # E a chave encontrada deriva exatamente o endereço alvo:
        self.assertEqual(info["p2pkh"],
                         p2pkh_address(pubkey_compressed(pubkey_point(found))))


class OnchainParseTest(unittest.TestCase):
    """Parsing de scripts de bloqueio (sem rede — dados fixos)."""

    GENESIS_SCRIPT = (
        "41"
        "04678afdb0fe5548271967f1a67130b7105cd6a828e03909a67962e0ea1f61deb6"
        "49f6bc3f4cef38c4f35504e51ec112de5c384df7ba0b8d578a4c702b6bf11d5f"
        "ac")

    def test_p2pk_uncompressed(self):
        from puzzle.onchain import parse_pubkey_script
        parsed = parse_pubkey_script(self.GENESIS_SCRIPT)
        self.assertEqual(parsed["format"], "p2pk")
        self.assertEqual(parsed["pubkey"],
                         "04678afdb0fe5548271967f1a67130b7105cd6a828e03909a67"
                         "962e0ea1f61deb649f6bc3f4cef38c4f35504e51ec112de5c38"
                         "4df7ba0b8d578a4c702b6bf11d5f")

    def test_p2tr_x_only(self):
        from puzzle.onchain import parse_pubkey_script
        x = "79be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798"
        parsed = parse_pubkey_script("5120" + x + "ac")
        self.assertEqual(parsed["format"], "p2tr-x-only")
        self.assertEqual(parsed["pubkey"], "02" + x)
        self.assertIn("paridade", parsed["note"])

    def test_p2pkh_is_not_p2pk(self):
        from puzzle.onchain import parse_pubkey_script
        self.assertIsNone(
            parse_pubkey_script("76a914751e76e8199196d454941c45d1b3a323f1433bd688ac"))


class AdapterTest(unittest.TestCase):
    """Extração de candidatas e encanamento do stub (sem GPU)."""

    def test_extract_candidates_ignores_pubkey(self):
        from puzzle.adapters import extract_candidates
        sample = (
            "Kangaroo: found private key!\n"
            "Key = 0x0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef\n"
            "PubKey = 0279be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798\n"
        )
        candidates = extract_candidates(sample)
        self.assertEqual(
            candidates,
            [0x0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef])

    def test_stub_adapter_end_to_end(self):
        # Stub "encontra" a chave plantada; a candidata passa na validação.
        from puzzle.adapters import run_stub
        planted = 0xABCDEF123
        result = run_stub(1, 10 ** 11, planted)
        self.assertIn(planted, result["candidates"])
        # validação real contra a pubkey derivada
        target = Target.from_pubkey_hex(
            pubkey_compressed(pubkey_point(planted)).hex())
        for k in result["candidates"]:
            if k == planted:
                self.assertTrue(target.matches(k, pubkey_point(k)))
                return
        self.fail("chave plantada não veio como candidata")

    def test_stub_no_key_in_range(self):
        from puzzle.adapters import run_stub
        result = run_stub(10 ** 9, 2 * 10 ** 9, 42)
        self.assertEqual(result["candidates"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
