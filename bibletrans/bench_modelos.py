"""Verbum Bench com modelos. Roda no Colab com GPU e usa a mesma divisao do bench.py.

Treino so no Novo Testamento. Teste em Rute, Jonas e Genesis 1.
Cada execucao acrescenta uma linha em resultados_modelos.csv (salve no Drive).

Experimentos
  nllb600_seco     NLLB 200 distilled 600M sem ajuste (so linguas que o NLLB conhece)
  nllb600_nt       NLLB 600M ajustado com o NT da lingua
  nllb1b3_nt       NLLB 200 distilled 1.3B ajustado com o NT (Adafactor, cabe numa T4)
  nllb1b3_parente  NLLB 1.3B com o NT e a lingua parente
Cada ajuste grava progresso_EXPERIMENTO_LINGUA.json com a curva de perda, o chrF++
de cada epoca e a evolucao de seis versiculos de exemplo.
  madlad3b_seco    MADLAD 400 3B sem ajuste (Apache 2.0), se a lingua tiver token
  nllb600_parente  NLLB 600M ajustado com o NT da lingua e a Biblia de uma lingua
                   parente (variavel PARENTE, ex sus-sus.txt), sem Rute, Jonas e Genesis 1

Uso
  python bench_modelos.py EXPERIMENTO ARQUIVO_EBIBLE [CODIGO_NLLB]
  exemplo  python bench_modelos.py nllb600_nt agr-agr.txt
O codigo NLLB e opcional. Sem ele, usa o da propria lingua se o NLLB a conhece,
senao empresta o token tpi_Latn (o ajuste ensina o que ele passa a significar).
"""
import os, sys, csv, json, time, random, urllib.request

RAW = "https://raw.githubusercontent.com/BibleNLP/ebible/main/"
NT_LIVROS = set("MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI 2TI TIT PHM "
                "HEB JAS 1PE 2PE 1JN 2JN 3JN JUD REV".split())
DADOS = os.environ.get("DADOS", "ebible")
SAIDA = os.environ.get("SAIDA", ".")
EPOCAS = int(os.environ.get("EPOCAS", "3"))
MAXLEN = int(os.environ.get("MAXLEN", "200"))


def baixar(rel):
    os.makedirs(DADOS, exist_ok=True)
    p = os.path.join(DADOS, os.path.basename(rel))
    if not os.path.exists(p):
        urllib.request.urlretrieve(RAW + rel, p)
    return [l.rstrip("\n").strip() for l in open(p, encoding="utf-8")]


def valido(t):
    return bool(t) and t != "<range>"


def dividir(vref, en, alvo):
    treino, teste = [], []
    for i, (livro, cap, _) in enumerate(vref):
        if not (valido(en[i]) and valido(alvo[i])):
            continue
        if livro in NT_LIVROS:
            treino.append(i)
        elif livro in ("RUT", "JON") or (livro == "GEN" and cap == 1):
            teste.append(i)
    return treino, teste


def codigo_nllb(lingua, texto, dado=None):
    if dado:
        return dado
    from transformers.models.nllb.tokenization_nllb import FAIRSEQ_LANGUAGE_CODES as COD
    latino = sum(c.isascii() for c in texto) > 0.7 * len(texto)
    for c in COD:
        if c.startswith(lingua + "_") and (c.endswith("Latn") or not latino):
            return c
    return "tpi_Latn"


def main():
    exp, arq = sys.argv[1], sys.argv[2]
    lingua = arq.split("-")[0]
    vref = []
    for l in baixar("metadata/vref.txt"):
        livro, r = l.split(); c, v = r.split(":"); vref.append((livro, int(c), int(v)))
    en = baixar("corpus/eng-engwebp.txt")
    alvo = baixar("corpus/" + arq)
    treino, teste = dividir(vref, en, alvo)
    src_tr, tgt_tr = [en[i] for i in treino], [alvo[i] for i in treino]
    src_te, ref_te = [en[i] for i in teste], [alvo[i] for i in teste]
    print(exp, arq, "treino", len(treino), "teste", len(teste), flush=True)

    import torch, sacrebleu
    t0 = time.time()
    if exp.startswith("nllb"):
        nome = {"nllb600": "facebook/nllb-200-distilled-600M",
                "nllb1b3": "facebook/nllb-200-distilled-1.3B"}[exp.split("_")[0]]
        cod = codigo_nllb(lingua, " ".join(tgt_tr[:50]), sys.argv[3] if len(sys.argv) > 3 else None)
        extra = []
        if exp.endswith("_parente"):
            par = baixar("corpus/" + os.environ["PARENTE"])
            fora = {i for i, (l, c, _) in enumerate(vref) if l in ("RUT", "JON") or (l == "GEN" and c == 1)}
            tr_p = [i for i, (l, c, v) in enumerate(vref) if valido(en[i]) and valido(par[i]) and i not in fora]
            random.Random(7).shuffle(tr_p)
            tr_p = tr_p[:int(os.environ.get("MAX_PARENTE", "16000"))]
            extra = [(en[i], par[i], os.environ.get("TOKEN_PARENTE", "pag_Latn")) for i in tr_p]
            print("parente", os.environ["PARENTE"], "versiculos", len(extra), flush=True)
        prog = os.path.join(SAIDA, f"progresso_{exp}_{lingua}.json")
        hip = nllb(nome, cod, src_tr, tgt_tr, src_te, ajustar=not exp.endswith("_seco"), extra=extra,
                   ref_te=ref_te, prog=prog)
    elif exp == "madlad3b_seco":
        cod = lingua
        hip = madlad(lingua, src_te)
        if hip is None:
            print("MADLAD nao tem token para", lingua); return
    else:
        raise SystemExit("experimento desconhecido " + exp)

    chrfpp = sacrebleu.metrics.CHRF(word_order=2)
    chrf3 = sacrebleu.metrics.CHRF(char_order=6, word_order=0, beta=3)
    linha = {"experimento": exp, "arquivo": arq, "lingua": lingua, "token": cod,
             "treino_nt": len(treino), "teste_at": len(teste),
             "chrfpp": round(chrfpp.corpus_score(hip, [ref_te]).score, 2),
             "chrf3": round(chrf3.corpus_score(hip, [ref_te]).score, 2),
             "minutos": round((time.time() - t0) / 60, 1)}
    print(linha, flush=True)
    p = os.path.join(SAIDA, "resultados_modelos.csv")
    novo = not os.path.exists(p)
    with open(p, "a", newline="", encoding="utf-8") as fo:
        w = csv.DictWriter(fo, fieldnames=list(linha))
        if novo:
            w.writeheader()
        w.writerow(linha)
    json.dump({"refs": ref_te[:40], "hip": hip[:40], "fonte": src_te[:40]},
              open(os.path.join(SAIDA, f"amostra_{exp}_{lingua}.json"), "w"), ensure_ascii=False, indent=1)


def nllb(nome, cod, src_tr, tgt_tr, src_te, ajustar, extra=(), ref_te=None, prog=None):
    """Ajusta e traduz. Grava o progresso (perda a cada 50 passos e chrF++ por epoca no
    teste do AT, so para acompanhar, o modelo final e sempre o da ultima epoca)."""
    import torch, sacrebleu
    from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
    tok = AutoTokenizer.from_pretrained(nome, src_lang="eng_Latn", tgt_lang=cod)
    mod = AutoModelForSeq2SeqLM.from_pretrained(nome).cuda()
    grande = "1.3B" in nome or "3.3B" in nome
    lote = int(os.environ.get("LOTE", "8" if grande else "16"))
    acum = int(os.environ.get("ACUM", "2" if grande else "1"))
    chrfpp = sacrebleu.metrics.CHRF(word_order=2)
    reg = {"modelo": nome, "token": cod, "lote": lote * acum, "epocas": EPOCAS, "maxlen": MAXLEN,
           "perda": [], "epoca": [], "amostras": [], "inicio": time.time()}

    def salvar():
        if prog:
            json.dump(reg, open(prog, "w"), ensure_ascii=False)

    def traduzir(textos, feixes):
        tok.tgt_lang = cod
        mod.eval(); out = []
        alvo_id = tok.convert_tokens_to_ids(cod)
        for k in range(0, len(textos), 16):
            b = tok(textos[k:k + 16], return_tensors="pt", padding=True, truncation=True, max_length=200).to("cuda")
            with torch.no_grad(), torch.autocast("cuda", dtype=torch.float16):
                g = mod.generate(**b, forced_bos_token_id=alvo_id, num_beams=feixes, max_new_tokens=256)
            out += tok.batch_decode(g, skip_special_tokens=True)
        return out

    def medir(ep):
        if ref_te:
            h = traduzir(src_te, 1)
            reg["epoca"].append({"epoca": ep, "chrfpp": round(chrfpp.corpus_score(h, [ref_te]).score, 2),
                                 "minutos": round((time.time() - reg["inicio"]) / 60, 1)})
            reg["amostras"].append({"epoca": ep, "hip": h[:6]})
            print("epoca", ep, "chrF++ AT", reg["epoca"][-1]["chrfpp"], flush=True)
            salvar()

    if ajustar:
        from transformers.optimization import Adafactor
        if grande:
            mod.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False}); mod.config.use_cache = False
        if os.environ.get("CONGELAR_EMB", "1" if grande else "0") == "1":
            for q in mod.get_input_embeddings().parameters():
                q.requires_grad = False
        treinaveis = [q for q in mod.parameters() if q.requires_grad]
        opt = Adafactor(treinaveis, lr=float(os.environ.get("LR", "1e-4")),
                        relative_step=False, scale_parameter=False)
        if ref_te:
            reg["fonte"], reg["refs"] = src_te[:6], ref_te[:6]
        passo, soma, n = 0, 0.0, 0
        for ep in range(EPOCAS):
            mod.train()
            lotes = []
            for c, grupo in ((cod, list(zip(src_tr, tgt_tr))), ("x", [(a, b) for a, b, _ in extra])):
                if not grupo:
                    continue
                c = cod if c == cod else extra[0][2]
                random.Random(ep).shuffle(grupo)
                lotes += [(c, grupo[k:k + lote]) for k in range(0, len(grupo), lote)]
            random.Random(100 + ep).shuffle(lotes)
            for j, (c, grupo) in enumerate(lotes):
                s, t = zip(*grupo)
                tok.tgt_lang = c
                b = tok(list(s), text_target=list(t), return_tensors="pt", padding=True,
                        truncation=True, max_length=MAXLEN).to("cuda")
                b["labels"][b["labels"] == tok.pad_token_id] = -100
                with torch.autocast("cuda", dtype=torch.float16):
                    perda = mod(**b).loss / acum
                perda.backward()
                if (j + 1) % acum == 0:
                    opt.step(); opt.zero_grad(); passo += 1
                soma += perda.item() * acum; n += 1
                if n == 50:
                    reg["perda"].append({"passo": passo, "epoca": round(ep + j / len(lotes), 3),
                                         "perda": round(soma / n, 4)})
                    soma, n = 0.0, 0
                    salvar()
            print("epoca", ep + 1, "perda", reg["perda"][-1]["perda"] if reg["perda"] else None, flush=True)
            medir(ep + 1)
        mod.config.use_cache = True
    out = traduzir(src_te, 4)
    reg["fim"] = time.time(); salvar()
    return out


def madlad(lingua, src_te):
    import torch
    from transformers import T5ForConditionalGeneration, T5Tokenizer
    nome = "google/madlad400-3b-mt"
    tok = T5Tokenizer.from_pretrained(nome)
    try:
        import pycountry
        l = pycountry.languages.get(alpha_3=lingua)
        cods = [c for c in (getattr(l, "alpha_2", None), lingua) if c]
    except Exception:
        cods = [lingua]
    cod = next((c for c in cods if tok.convert_tokens_to_ids(f"<2{c}>") != tok.unk_token_id), None)
    if cod is None:
        return None
    mod = T5ForConditionalGeneration.from_pretrained(nome, torch_dtype=torch.float16).cuda().eval()
    out = []
    for k in range(0, len(src_te), 8):
        b = tok([f"<2{cod}> {s}" for s in src_te[k:k + 8]], return_tensors="pt", padding=True).to("cuda")
        with torch.no_grad():
            g = mod.generate(**b, num_beams=4, max_new_tokens=256)
        out += tok.batch_decode(g, skip_special_tokens=True)
    return out


if __name__ == "__main__":
    main()
