<div align="center">

<img src="docs/simbolo.svg" width="110" alt="Jerusalem cross">

# Bible Translation Assistant

**Machine drafts of Scripture for languages that only have the New Testament.**
Built on Meta's NLLB. Free, local, no API key. Every draft requires validation by native speakers.

[![Live page](https://img.shields.io/badge/Live%20page-open-D4AF37?style=for-the-badge&labelColor=0a0a0a)](https://samuelpedroso-dev.github.io/bible-translation-assistant/)
[![Tests and training](https://img.shields.io/badge/Tests%20and%20training-dashboard-c9d1d9?style=for-the-badge&labelColor=0a0a0a)](https://samuelpedroso-dev.github.io/bible-translation-assistant/painel.html)
[![Field collection app](https://img.shields.io/badge/Field%20collection-offline%20app-c9d1d9?style=for-the-badge&labelColor=0a0a0a)](https://samuelpedroso-dev.github.io/bible-translation-assistant/coleta/)
![NLLB](https://img.shields.io/badge/built%20on-NLLB-c9d1d9?style=for-the-badge&labelColor=0a0a0a)
![License](https://img.shields.io/badge/license-MIT-c9d1d9?style=for-the-badge&labelColor=0a0a0a)

</div>

## What it does
- Chat interface that prepares a language, trains a model, and drafts books after your approval.
- Parallel PDF typesetting in the style of classic parallel Bibles, source on the left and draft on the right.
- Training on Google Colab (free T4), inference on your own CPU through CTranslate2.
- Automatic diary and markdown report, ready to document and publish.
- Browser agent layer (Playwright and an optional local LLM) for research.

## Quick start
```
pip install -r requirements.txt
git clone https://github.com/christos-c/bible-corpus dados/bible-corpus
python app.py
```

Open http://127.0.0.1:8000. The same screen is also published as a [live page](https://samuelpedroso-dev.github.io/bible-translation-assistant/), connected to your local engine when it is running.

In the chat type `prepare dinka` style commands in Portuguese, starting with `ajuda`. Train with `treinar dinka`, open the generated notebook on Colab, download the model, unzip into `modelos/dik_Latn`, then `importar modelo dinka`, `aprovar dinka` and `traduzir Rute para dinka`.

## Verbum Bench
An honest test for low resource Bible translation. Models train on the New Testament only and are scored with chrF++ on Ruth, Jonah and Genesis 1, which they never see. 122 eBible languages from 26 families, 70 of them unknown to NLLB. Without any neural network the best baseline reaches a median of 24.0.

| Language | System | chrF++ on the Old Testament |
|---|---|---|
| Yalunka (yal), unknown to NLLB | Best baseline, copying Susu | 29.5 |
| Yalunka | NLLB 600M fine tuned on the New Testament | 37.0 |
| Yalunka | NLLB 600M fine tuned with the New Testament and Susu, a sister language | 38.6 |

### Watch the Yalunka test
[![Verbum Bench, the Yalunka test](docs/media/verbum_yalunka_capa.jpg)](https://samuelpedroso-dev.github.io/bible-translation-assistant/media/verbum_yalunka.mp4)

35 second video of the experiment above. Click the cover to play it.

Results, training curves and sample translations are on the [dashboard](https://samuelpedroso-dev.github.io/bible-translation-assistant/painel.html). Baselines come from `bibletrans/bench.py`, model runs from `bibletrans/bench_modelos.py` on Colab, and `bibletrans/painel.py` rebuilds the dashboard from `docs/resultados`.

The live page also translates without the local engine. It runs the base NLLB 600M inside your browser (about 900 MB on first use, then cached), without the project's fine tuning.

## Models in testing
| Model | Language | chrF++ before | chrF++ after | Status |
|---|---|---|---|---|
| Verbum Dinka 1.0 | Dinka (dik) | 18.2 | 49.5 | testing |
| Verbum Kabyle 1.0 | Kabyle (kab) | 32.1 | 37.9 | testing |
| Verbum Wolof 1.0 | Wolof (wol) | 36.8 | 44.6 | testing |

All three are NLLB 200 distilled 600M fine tuned on English (WEB) to New Testament verse pairs, 4 epochs on a free Colab T4. Scores are on 100 held out New Testament verses, so they measure in domain quality only.

**Held out Old Testament evaluation (running).** `bibletrans/treino_at.py` trains on the New Testament only and scores Ruth, Jonah and Genesis 1, which the model never sees, using chrF3 as in the eBible benchmark (Akerman et al., 2023). First languages are Shona (known to NLLB) and Q'eqchi' (unknown to NLLB). Results will be added here.

## Run a model locally
Training happens on Colab, translation runs on your own CPU with no GPU and no internet.

1. On Colab run `python treino.py Wolof-NT wol_Latn`. It trains, converts the model to CTranslate2 int8 (about 600 MB) and writes `modelo_wol_Latn.zip`.
2. Download the zip from the Colab file panel before the session ends, the runtime is erased when it disconnects.
3. Unzip it inside `modelos/wol_Latn/`. The engine finds the files either there or in the `modelo_ct2` folder the zip creates.
4. Run `python app.py`, open http://127.0.0.1:8000, choose the model and type `aprovar wolof`, then `traduzir Rute para wolof`.

## Field collection for languages with no Scripture
Most languages still waiting have no written text at all, and research on extremely low resource translation is consistent that parallel sentences, not grammar descriptions, are what a model needs. The project therefore includes a collection loop.

1. **Collect.** The [field collection app](https://samuelpedroso-dev.github.io/bible-translation-assistant/coleta/) runs on a phone and works offline. A speaker sees a sentence in Portuguese (with English), writes how it is said and records it. It ships with 92 everyday sentences written for the project and the 678 verses of Mark from the WEB, shortest first. Any list can be imported. Nothing leaves the device until it is exported, and the app asks for the speaker's consent first.
2. **Train.** `bibletrans/treino_coleta.py` merges exports from several phones and speakers, holds out 10% to measure chrF++, and fine tunes NLLB from Portuguese. For a language NLLB does not know, a related language code is used as the target tag.
3. **Close the loop.** The script drafts every sentence not yet collected, ranks them by the model's confidence and writes `proximas.json`. Imported into the app, the least certain sentences come first with the model's draft, so speakers correct instead of writing from scratch, and every correction becomes training data for the next round.

Audio is kept with each sentence for future speech work (Meta's MMS already covers speech recognition and synthesis for 1,107 languages).

## Sources and licensing
Parallel data from the christos-c bible-corpus. Related work and benchmarks in the eBible corpus by SIL and partners. English source text is the World English Bible (public domain), because the ESV does not allow translation into other languages without permission. The Yalunka video uses photos of the Fouta Djallon by Maarten van der Bent (CC BY-SA 2.0, Wikimedia Commons), a Bible photo from Unsplash, and music and sound effects from Pixabay under the Pixabay Content License. The Jerusalem cross used by the interface and the PDF cover is an original vector drawing. The code is MIT. The DejaVu fonts in `fonts/` keep their own free license, and the NLLB model weights keep Meta's license, which is non commercial.

## Responsible use
Output is a draft, not a Bible translation. It must be reviewed and approved by native speakers and qualified translators before any use.

See [ROADMAP.md](ROADMAP.md).

## License

MIT. See [LICENSE](LICENSE).

<div align="center">

Built by [Samuel Pedroso](https://github.com/Samuelpedroso-dev) · [LinkedIn](https://linkedin.com/in/samuelpedroso)

</div>
