#!/usr/bin/env python3
"""Recorta o relevo oficial da cidade a partir do pacote do Serviço Geológico (uma vez só).

Fonte: Carta de suscetibilidade de Dom Pedrito, CPRM 2014, Produtos MDE
(https://rigeo.sgb.gov.br/handle/doc/15101). O pacote tem 7,8 GB; aqui só o modelo do
terreno (MDE/MDT) é lido, em partes. Precisa do GDAL. Roda no GitHub (relevo.yml).
"""
import os
import struct
import subprocess
import sys
import time
import urllib.request
import zlib

URL = "https://rigeo.sgb.gov.br/bitstreams/13412527-594f-4f23-a192-6dcc409f5e06/download"
CAIXA = (-54.705, -30.955, -54.640, -31.010)  # oeste, norte, leste, sul
TEMP = os.environ.get("RELEVO_TEMP", "/tmp/relevo")


def pede(ini, fim):
    for n in range(8):
        try:
            r = urllib.request.Request(URL, headers={"Range": f"bytes={ini}-{fim}", "User-Agent": "nivel-do-rio-dom-pedrito/1.0"})
            return urllib.request.urlopen(r, timeout=90)
        except Exception as e:
            print("nova tentativa:", e, flush=True)
            time.sleep(5 * (n + 1))
    sys.exit("o acervo não respondeu")


def indice():
    r = pede(0, 0)
    total = int(r.headers["Content-Range"].split("/")[1])
    base = total - 120000
    t = pede(base, total - 1).read()
    e = t.rfind(b"PK\x05\x06")
    n, _, cd = struct.unpack("<HII", t[e + 10:e + 20])
    loc = t.rfind(b"PK\x06\x07", 0, e)
    if loc >= 0:
        o = struct.unpack("<Q", t[loc + 8:loc + 16])[0] - base
        n, _, cd = struct.unpack("<QQQ", t[o + 32:o + 56])
    q, itens = cd - base, {}
    for _ in range(n):
        met = struct.unpack("<H", t[q + 10:q + 12])[0]
        cs, us, nl, xl, cl = struct.unpack("<IIHHH", t[q + 20:q + 34])
        of = struct.unpack("<I", t[q + 42:q + 46])[0]
        nome = t[q + 46:q + 46 + nl].decode("latin1")
        x, fim = q + 46 + nl, q + 46 + nl + xl
        while x < fim:
            i, tam = struct.unpack("<HH", t[x:x + 4])
            if i == 1:
                k = x + 4
                if us == 0xFFFFFFFF:
                    us = struct.unpack("<Q", t[k:k + 8])[0]; k += 8
                if cs == 0xFFFFFFFF:
                    cs = struct.unpack("<Q", t[k:k + 8])[0]; k += 8
                if of == 0xFFFFFFFF:
                    of = struct.unpack("<Q", t[k:k + 8])[0]
            x += 4 + tam
        itens[nome] = (met, cs, us, of)
        q += 46 + nl + xl + cl
    return itens


def extrai(nome, item):
    met, cs, us, of = item
    cab = pede(of, of + 29).read()
    nl, xl = struct.unpack("<HH", cab[26:30])
    pos, fim = of + 30 + nl + xl, of + 30 + nl + xl + cs
    d = zlib.decompressobj(-15) if met == 8 else None
    destino = os.path.join(TEMP, os.path.basename(nome))
    feito, ini, marco = 0, time.time(), 0
    with open(destino, "wb") as f:
        while pos < fim:
            r = pede(pos, fim - 1)
            try:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    pos += len(b)
                    s = d.decompress(b) if d else b
                    f.write(s)
                    feito += len(s)
                    if feito - marco > 1e9:
                        marco = feito
                        print(f"  {nome}: {feito/1e9:.1f} de {us/1e9:.1f} GB, {(time.time()-ini)/60:.1f} min", flush=True)
            except Exception as e:
                print("  caiu, continua de onde parou:", e, flush=True)
        if d:
            s = d.flush(); f.write(s); feito += len(s)
    print(f"{nome}: {feito} bytes, esperado {us}", flush=True)
    assert feito == us


if __name__ == "__main__":
    os.makedirs(TEMP, exist_ok=True)
    itens = indice()
    for nome in ("MDE/MDT.img", "MDE/MDT.img.aux.xml", "MDE/MDT.img.xml", "MDE/MDT.ige"):
        if nome in itens:
            extrai(nome, itens[nome])
    img = os.path.join(TEMP, "MDT.img")
    subprocess.run(["gdalinfo", img], check=True)
    os.makedirs("mapa", exist_ok=True)
    o, n, l, s = CAIXA
    subprocess.run(["gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:31981", "-te_srs", "EPSG:4326", "-te", str(o), str(s), str(l), str(n),
                    "-tr", "2.5", "2.5", "-r", "bilinear", "-ot", "Float32", "-dstnodata", "-9999", "-co", "COMPRESS=DEFLATE", "-co", "PREDICTOR=3",
                    "-co", "ZLEVEL=9", img, "mapa/relevo-cidade.tif"], check=True)
    subprocess.run(["gdalinfo", "-stats", "mapa/relevo-cidade.tif"], check=True)
