"""Gera docs/painel.html, o painel do Verbum Bench, a partir dos resultados.

Entradas em docs/resultados
  reguas.csv             reguas sem rede neural das 123 linguas (bench.py)
  modelos.csv            uma linha por experimento com modelo (bench_modelos.py)
  progresso_*.json       curva de perda e chrF++ por epoca de cada treino
  amostra_*.json         traducoes de exemplo de cada experimento

Uso  python bibletrans/painel.py
"""
import os, csv, json, glob

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(RAIZ, "docs", "resultados")

NOMES = {
    "copia_ingles": "Cópia do inglês", "copia_parente": "Cópia da língua parente",
    "memoria": "Memória de versículos", "palavra": "Palavra por palavra",
    "nllb600_seco": "NLLB 600M sem ajuste", "nllb600_nt": "NLLB 600M ajustado com o NT",
    "nllb600_parente": "NLLB 600M com o NT e a língua parente",
    "nllb1b3_nt": "NLLB 1,3B ajustado com o NT",
    "nllb1b3_parente": "NLLB 1,3B com o NT e a língua parente",
    "madlad3b_seco": "MADLAD 400 3B sem ajuste",
}
LINGUAS = {"yal": "Yalunka", "kik": "Quicuio", "som": "Somali", "ceb": "Cebuano",
           "hat": "Crioulo haitiano", "hui": "Huli", "cac": "Kaqchikel", "qub": "Quíchua de Huallaga"}


def ler_csv(nome):
    p = os.path.join(RES, nome)
    return list(csv.DictReader(open(p, encoding="utf-8"))) if os.path.exists(p) else []


def main():
    reguas = ler_csv("reguas.csv")
    modelos = ler_csv("modelos.csv")
    progresso = {}
    for p in sorted(glob.glob(os.path.join(RES, "progresso_*.json"))):
        chave = os.path.basename(p)[len("progresso_"):-5]
        progresso[chave] = json.load(open(p, encoding="utf-8"))
    amostras = {}
    for p in sorted(glob.glob(os.path.join(RES, "amostra_*.json"))):
        chave = os.path.basename(p)[len("amostra_"):-5]
        amostras[chave] = json.load(open(p, encoding="utf-8"))
    dados = {"reguas": reguas, "modelos": modelos, "progresso": progresso,
             "amostras": amostras, "nomes": NOMES, "linguas": LINGUAS}
    html = open(os.path.join(RAIZ, "bibletrans", "painel_modelo.html"), encoding="utf-8").read()
    html = html.replace("/*DADOS*/null", json.dumps(dados, ensure_ascii=False).replace("</", "<\\/"))
    saida = os.path.join(RAIZ, "docs", "painel.html")
    open(saida, "w", encoding="utf-8").write(html)
    print("painel gerado", saida, len(reguas), "linguas", len(modelos), "experimentos", len(progresso), "curvas")


if __name__ == "__main__":
    main()
