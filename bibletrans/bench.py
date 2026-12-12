"""Verbum Bench. Teste honesto de traducao do Novo para o Antigo Testamento.

Protocolo
  Treino, somente versiculos do Novo Testamento da lingua alvo.
  Teste, Rute, Jonas e Genesis 1, que nunca entram no treino.
  Fonte inglesa, World English Bible (eng-engwebp), dominio publico.
  Metrica principal, chrF++ (sacrebleu, word_order 2). Tambem chrF3 como no eBible.

Reguas que nao usam rede neural, para saber quanto um modelo realmente acrescenta
  copia_ingles     devolve o proprio ingles
  copia_parente    devolve o versiculo da lingua mais parecida do conjunto,
                   escolhida so pelo Novo Testamento
  memoria          busca o versiculo do NT mais parecido em ingles e devolve a
                   traducao dele na lingua alvo
  palavra          troca cada palavra inglesa pela palavra alvo mais alinhada no NT

Uso
  python -I bibletrans/bench.py PASTA_EBIBLE saida/bench
A pasta precisa ter eng-engwebp.txt e os arquivos das linguas (formato eBible,
um versiculo por linha, alinhado ao vref.txt). O vref vem como terceiro argumento
ou de PASTA_EBIBLE/../vref.txt.
"""
import sys, os, re, csv, json, collections

NT_LIVROS = set("MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI 2TI TIT PHM "
                "HEB JAS 1PE 2PE 1JN 2JN 3JN JUD REV".split())
FONTE = "eng-engwebp.txt"
PAL = re.compile(r"\w+", re.U)


def ler_vref(p):
    out = []
    for linha in open(p, encoding="utf-8"):
        livro, resto = linha.split()
        cap, ver = resto.split(":")
        out.append((livro, int(cap), int(ver)))
    return out


def ler_biblia(p):
    return [l.rstrip("\n").strip() for l in open(p, encoding="utf-8")]


def valido(t):
    return bool(t) and t != "<range>"


def eh_teste(ref):
    livro, cap, _ = ref
    return livro in ("RUT", "JON") or (livro == "GEN" and cap == 1)


def dividir(vref, en, alvo):
    treino, teste = [], []
    for i, ref in enumerate(vref):
        if not (valido(en[i]) and valido(alvo[i])):
            continue
        if ref[0] in NT_LIVROS:
            treino.append(i)
        elif eh_teste(ref):
            teste.append(i)
    return treino, teste


def toks(t):
    return PAL.findall(t.lower())


def main():
    pasta, saida = sys.argv[1], sys.argv[2]
    vref_p = sys.argv[3] if len(sys.argv) > 3 else os.path.join(pasta, "..", "vref.txt")
    os.makedirs(saida, exist_ok=True)
    import sacrebleu
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import linear_kernel
    chrfpp = sacrebleu.metrics.CHRF(word_order=2)
    chrf3 = sacrebleu.metrics.CHRF(char_order=6, word_order=0, beta=3)

    vref = ler_vref(vref_p)
    en = ler_biblia(os.path.join(pasta, FONTE))
    arquivos = sorted(f for f in os.listdir(pasta) if f.endswith(".txt") and not f.startswith("eng-"))
    biblias = {f: ler_biblia(os.path.join(pasta, f)) for f in arquivos}
    meta = {}
    meta_p = os.path.join(pasta, "..", "lang_details.tsv")
    if os.path.exists(meta_p):
        meta = {r["file"]: r for r in csv.DictReader(open(meta_p, encoding="utf-8"), delimiter="\t")}
    nllb = set()
    nllb_p = os.path.join(pasta, "..", "nllb_codes.txt")
    if os.path.exists(nllb_p):
        nllb = {c.split("_")[0] for c in open(nllb_p).read().split()}

    # versiculos do NT presentes em todas as biblias, para comparar linguas entre si
    comuns = [i for i, r in enumerate(vref) if r[0] in NT_LIVROS and valido(en[i])
              and all(valido(b[i]) for b in biblias.values())]
    amostra = comuns[::max(1, len(comuns) // 800)][:800]
    perfil_txt = [" ".join(b[i] for i in amostra) for b in biblias.values()]
    vet = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True, min_df=2)
    perfis = vet.fit_transform(perfil_txt)
    sim = linear_kernel(perfis)
    nomes = list(biblias)
    dev = amostra[:300]

    divisao, linhas = {}, []
    for a, f in enumerate(nomes):
        alvo = biblias[f]
        treino, teste = dividir(vref, en, alvo)
        if len(teste) < 50 or len(treino) < 5000:
            continue
        refs = [alvo[i] for i in teste]
        res = {"arquivo": f, "lingua": f.split("-")[0],
               "familia": meta.get(f, {}).get("family", ""),
               "no_nllb": "sim" if f.split("-")[0] in nllb else "nao",
               "treino_nt": len(treino), "teste_at": len(teste)}

        def nota(chave, hip):
            res[chave] = round(chrfpp.corpus_score(hip, [refs]).score, 2)
            res[chave + "_chrf3"] = round(chrf3.corpus_score(hip, [refs]).score, 2)
            return hip

        nota("copia_ingles", [en[i] for i in teste])

        # parente mais proximo, escolhido no NT (nunca no teste)
        cand = [b for b in sim[a].argsort()[::-1] if b != a][:4]
        melhor, mnota = None, -1
        for b in cand:
            s = chrfpp.corpus_score([biblias[nomes[b]][i] for i in dev],
                                    [[alvo[i] for i in dev]]).score
            if s > mnota:
                melhor, mnota = b, s
        outra = biblias[nomes[melhor]]
        nota("copia_parente", [outra[i] if valido(outra[i]) else en[i] for i in teste])
        res["parente"] = nomes[melhor].split("-")[0]

        # memoria de traducao, busca o versiculo do NT mais parecido em ingles
        tf = TfidfVectorizer(analyzer="word", sublinear_tf=True)
        mat = tf.fit_transform([en[i] for i in treino])
        q = tf.transform([en[i] for i in teste])
        mais = linear_kernel(q, mat).argmax(axis=1)
        nota("memoria", [alvo[treino[j]] for j in mais])

        # palavra por palavra, com dicionario aprendido por alinhamento no NT
        nota("palavra", palavra_por_palavra([en[i] for i in treino], [alvo[i] for i in treino],
                                            [en[i] for i in teste]))

        divisao[f] = {"treino": treino, "teste": teste}
        linhas.append(res)
        print(f, {k: v for k, v in res.items() if k in ("copia_ingles", "copia_parente", "memoria", "palavra", "parente")}, flush=True)

    campos = list(linhas[0].keys())
    with open(os.path.join(saida, "reguas.csv"), "w", newline="", encoding="utf-8") as fo:
        w = csv.DictWriter(fo, fieldnames=campos)
        w.writeheader(); w.writerows(linhas)
    json.dump({"fonte": FONTE, "teste": "RUT, JON, GEN 1", "indices_vref": divisao},
              open(os.path.join(saida, "divisao.json"), "w"))
    print("linguas", len(linhas))


def palavra_por_palavra(src, trg, teste):
    import tempfile
    from eflomal import Aligner
    s = [" ".join(toks(t)) for t in src]
    t = [" ".join(toks(x)) for x in trg]
    with tempfile.TemporaryDirectory() as d:
        fw = os.path.join(d, "fwd")
        Aligner().align(s, t, links_filename_fwd=fw, quiet=True)
        conta = collections.defaultdict(collections.Counter)
        for ss, tt, ln in zip(s, t, open(fw, encoding="utf-8")):
            sw, tw = ss.split(), tt.split()
            for par in ln.split():
                i, j = map(int, par.split("-"))
                if i < len(sw) and j < len(tw):
                    conta[sw[i]][tw[j]] += 1
    dic = {w: c.most_common(1)[0][0] for w, c in conta.items() if sum(c.values()) >= 2}
    return [" ".join(dic.get(w, w) for w in toks(x)) for x in teste]


if __name__ == "__main__":
    main()
