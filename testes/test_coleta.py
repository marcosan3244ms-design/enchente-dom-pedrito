import json
import os
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(AQUI, "..", "coletor"), AQUI]
import coleta
import gera_amostra

gera_amostra.grava()
AGORA = coleta.epoch("2026-12-27 10:05:00")


def fonte(nome):
    txt = coleta.le(os.path.join(AQUI, "amostra", nome))
    return lambda: json.loads(txt) if nome.endswith("json") else txt


def quebra():
    raise OSError("fora do ar")


class Coleta(unittest.TestCase):
    def dados(self, cota=None, chuva=None, defesa=None, antes=None):
        return coleta.monta(AGORA, cota or fonte("cota.csv"), chuva or fonte("chuva.csv"),
                            defesa or fonte("defesa.json"), antes or {})

    def test_leitura_real(self):
        d = self.dados()
        self.assertEqual(d["sace"]["serie"][-1], [coleta.epoch("2026-12-27 09:30:00"), 1198])
        self.assertEqual(len(d["sace"]["serie"]), 72 * 4 + 1)
        self.assertEqual(d["defesa"]["altitude_m"], 128.39)
        self.assertLessEqual(abs(d["defesa"]["serie"][-1][1] - 1198), 1)
        self.assertLessEqual(abs(d["defesa"]["divergencia_cm"]), 3)

    def test_conversao_bate_com_sace(self):
        d = self.dados()
        oficial = dict(map(tuple, d["sace"]["serie"]))
        erros = [abs(v - oficial[t]) for t, v in d["defesa"]["serie"] if t in oficial]
        self.assertGreater(len(erros), 60)
        self.assertLessEqual(max(erros), 6)

    def test_sace_fora_mantem_ultima_boa(self):
        antes = self.dados()
        d = self.dados(cota=quebra, antes=antes)
        self.assertFalse(d["sace"]["ok"])
        self.assertEqual(d["sace"]["serie"], antes["sace"]["serie"])
        self.assertTrue(d["defesa"]["ok"])

    def test_defesa_fora_nao_derruba(self):
        d = self.dados(defesa=quebra)
        self.assertTrue(d["sace"]["ok"])
        self.assertEqual(d["defesa"], {"serie": [], "ok": False})
        erro = lambda: [{"errors": [{"message": "Erro interno"}]}]
        self.assertFalse(self.dados(defesa=erro)["defesa"]["ok"])

    def test_chuva_fora_nao_derruba(self):
        d = self.dados(chuva=quebra)
        self.assertTrue(d["sace"]["ok"])
        self.assertIsNone(d["sace"]["chuva24"])

    def test_tudo_fora_sem_historico(self):
        with self.assertRaises(SystemExit):
            self.dados(cota=quebra, defesa=quebra)

    def test_falha_de_sensor(self):
        base = [(i * 900, 1190.0) for i in range(6)]
        zero = base + [(6 * 900, 0.0)]
        self.assertEqual(coleta.limpa_nivel(zero, 1e9), base)
        pico = base[:3] + [(3 * 900, 1500.0)] + base[4:]
        self.assertNotIn(1500.0, [v for _, v in coleta.limpa_nivel(pico, 1e9)])
        novo = base + [(6 * 900, 1320.0)]
        self.assertEqual(coleta.limpa_nivel(novo, 1e9)[-1][1], 1190.0)
        confirmado = novo + [(7 * 900, 1325.0)]
        self.assertEqual(coleta.limpa_nivel(confirmado, 1e9)[-1][1], 1325.0)

    def test_estacoes_que_nao_batem_sao_marcadas(self):
        resp = fonte("defesa.json")()
        for r in resp:
            for i in r["data"]["historic"]["items"]:
                i["rio_nivel"] += 0.4
        d = self.dados(defesa=lambda: resp)
        self.assertFalse(d["defesa"]["confiavel"])
        self.assertAlmostEqual(d["defesa"]["divergencia_cm"], 40, delta=4)
        self.assertAlmostEqual(d["defesa"]["serie"][-1][1], 1237, delta=4)  # sem ajuste que esconda a diferença


if __name__ == "__main__":
    unittest.main()
