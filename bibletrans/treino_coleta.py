"""Treina um modelo com frases coletadas pelo app de coleta e fecha o ciclo com os falantes.

Uso no Colab (GPU):
    python treino_coleta.py coleta1.json [coleta2.json ...] --frases frases.json --token grn_Latn

O que faz
  1. Junta as coletas (vários aparelhos e falantes), descarta itens sem texto.
  2. Separa 10% para medir a qualidade (chrF++), treina o NLLB nos outros 90%.
  3. Para cada frase ainda não coletada, gera um rascunho e mede a confiança do modelo.
  4. Grava proximas.json, uma lista para importar no app, com as frases em que o modelo
     está menos seguro primeiro e o rascunho de cada uma, para o falante corrigir.

--token  código NLLB usado como etiqueta da língua de chegada. Para uma língua que o NLLB
         não conhece, use o de uma língua aparentada (ex. grn_Latn para línguas tupi).
--fonte  pt (padrão) traduz do português, en traduz do inglês.
"""
import argparse, json, os, random, re, math

ap = argparse.ArgumentParser()
ap.add_argument("coletas", nargs="+")
ap.add_argument("--frases", default="frases.json")
ap.add_argument("--token", required=True)
ap.add_argument("--fonte", choices=["pt", "en"], default="pt")
ap.add_argument("--proximas", type=int, default=60)
ap.add_argument("--epocas", type=int, default=0)
ap.add_argument("--seco", action="store_true", help="só prepara os dados, sem treinar")
a = ap.parse_args()

# 1. juntar coletas, o registro mais recente de cada frase vence
reg, projeto = {}, {}
for c in a.coletas:
    d = json.load(open(c, encoding="utf-8"))
    projeto = d.get("projeto") or projeto
    for r in d.get("registros", []):
        k = r["chave"]
        if k not in reg or reg[k]["data"] < r["data"]:
            reg[k] = r
# cada frase entra só se tiver texto na língua de partida escolhida, para não misturar idiomas
src_de = lambda r: (r.get("fonte_pt") if a.fonte == "pt" else r.get("fonte_en")) or ""
pares = [(src_de(r), r["traducao"].strip(), r) for r in reg.values() if r.get("traducao", "").strip() and src_de(r)]
lingua = projeto.get("lingua", "lingua")
print("lingua", lingua, "registros", len(reg), "com texto", len(pares),
      "incertos", sum(1 for p in pares if p[2].get("incerto")), flush=True)

# frases ainda não coletadas
pac = json.load(open(a.frases, encoding="utf-8"))["pacotes"]
campo = "pt" if a.fonte == "pt" else "en"
faltam = [(p["id"], it) for p in pac for it in p["itens"] if it.get(campo) and "%s:%s" % (p["id"], it["id"]) not in reg]
print("frases ainda não coletadas", len(faltam), flush=True)
if len(pares) < 20:
    raise SystemExit("Poucas frases com texto (%d). Colete pelo menos 20 antes de treinar." % len(pares))
if a.seco:
    raise SystemExit(0)

random.Random(7).shuffle(pares)
n_teste = max(5, len(pares) // 10)
teste, treino = pares[:n_teste], pares[n_teste:]
# frases marcadas como incertas pesam menos: entram uma vez, as seguras entram duas
treino_x = [(s, t) for s, t, r in treino for _ in range(1 if r.get("incerto") else 2)]
epocas = a.epocas or max(4, min(30, 3000 // max(1, len(treino_x))))

import torch, sacrebleu
from transformers import (AutoTokenizer, AutoModelForSeq2SeqLM, Seq2SeqTrainer,
                          Seq2SeqTrainingArguments, DataCollatorForSeq2Seq)
from datasets import Dataset

M = "facebook/nllb-200-distilled-600M"
SRC = "por_Latn" if a.fonte == "pt" else "eng_Latn"
tok = AutoTokenizer.from_pretrained(M, src_lang=SRC, tgt_lang=a.token)
mod = AutoModelForSeq2SeqLM.from_pretrained(M)
dev = "cuda" if torch.cuda.is_available() else "cpu"
mod.to(dev)
CHRF = sacrebleu.metrics.CHRF(word_order=2)


def gerar(textos, pontuar=False):
    mod.eval(); out, conf = [], []
    for i in range(0, len(textos), 16):
        x = tok(textos[i:i + 16], return_tensors="pt", padding=True, truncation=True, max_length=200).to(dev)
        with torch.no_grad():
            y = mod.generate(**x, forced_bos_token_id=tok.convert_tokens_to_ids(a.token), num_beams=4,
                             max_new_tokens=200, max_length=None, output_scores=pontuar, return_dict_in_generate=True)
        out += tok.batch_decode(y.sequences, skip_special_tokens=True)
        if pontuar:
            conf += [math.exp(float(s)) for s in y.sequences_scores]
    return (out, conf) if pontuar else out


nota = lambda ps: round(CHRF.corpus_score(gerar([p[0] for p in ps]), [[p[1] for p in ps]]).score, 1)
antes = nota(teste)
print("chrF++ antes", antes, "em", len(teste), "frases separadas", flush=True)

prep = lambda e: tok(e["s"], text_target=e["t"], truncation=True, max_length=200)
ds = Dataset.from_list([{"s": s, "t": t} for s, t in treino_x]).map(prep, remove_columns=["s", "t"])
args = Seq2SeqTrainingArguments(output_dir="out_coleta", per_device_train_batch_size=8, gradient_accumulation_steps=2,
                                learning_rate=1e-4, optim="adafactor", num_train_epochs=epocas, warmup_steps=20,
                                fp16=torch.cuda.is_available(), logging_steps=25, save_strategy="no", report_to=[])
Seq2SeqTrainer(model=mod, args=args, train_dataset=ds, data_collator=DataCollatorForSeq2Seq(tok, model=mod)).train()
depois = nota(teste)
print("chrF++ depois", depois, flush=True)

# 3 e 4. rascunhos e prioridade pelas frases de menor confiança
fontes = [it[campo] for _, it in faltam]
rasc, conf = gerar(fontes, pontuar=True) if faltam else ([], [])
ordem = sorted(range(len(faltam)), key=lambda i: conf[i])[:a.proximas]
itens = []
for i in ordem:
    pid, it = faltam[i]
    itens.append(dict(it, id=it["id"], origem=pid, rascunho=rasc[i], confianca=round(conf[i], 3)))
slug = re.sub(r"[^a-z0-9]+", "", lingua.lower()) or "lingua"
prox = {"id": "proximas-" + slug, "nome": "Próximas frases de " + lingua + " (rodada " + str(len(pares)) + ")",
        "fonte": "Escolhidas pelo modelo, menor confiança primeiro", "itens": itens}
json.dump(prox, open("proximas.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump({"lingua": lingua, "token": a.token, "fonte": a.fonte, "frases_treino": len(treino), "frases_teste": len(teste),
           "epocas": epocas, "chrf_antes": antes, "chrf_depois": depois},
          open("relatorio_coleta.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
mod.save_pretrained("modelo_coleta"); tok.save_pretrained("modelo_coleta")
print("RESUMO", lingua, "antes", antes, "depois", depois, "proximas", len(itens), flush=True)
print("PRONTO proximas.json relatorio_coleta.json", flush=True)
