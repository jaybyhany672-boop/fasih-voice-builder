# fasih-voice-builder

GitHub Actions pipeline that builds the [Fasih](https://github.com/PlanetBlindTech/Fasih-Android)
engine (RHVoice plus Fasih's unit-selection backend) and trains a **premium** Fasih voice from a
recorded corpus, then prunes and packs it.

The repository holds only the workflow. Each run clones `PlanetBlindTech/Fasih-Android` at the ref
you pick, so the build always uses the current upstream sources and nothing here duplicates them.

## Run it

Actions -> **build-fasih-voice** -> *Run workflow*.

| input | meaning |
|---|---|
| `mode` | `smoke` builds the engine and runs the whole chain on a tiny espeak-ng corpus (chain test only). `corpus` trains from a real corpus. |
| `voice_name` | the voice folder name, ASCII, no spaces (e.g. `Marco`) |
| `language` | `Arabic`, `English` or `French` |
| `gender` | `male` or `female` |
| `corpus_url` | archive URL for `mode=corpus`: a `.zip`/`.tar.gz`/`.tar.zst` holding `metadata.csv` (`id|text`) and `wavs/ID.wav` |
| `fasih_ref` | branch or tag of `PlanetBlindTech/Fasih-Android` (default `main`) |
| `smoke_clips` | smoke mode: how many espeak-ng clips to generate (default 5) |
| `workers` | parallel workers for training (default 4) |

The result is the artifact `fasih-voice-<name>`: the finished voice folder plus the voice pack
(`Fasih-voice-<name>.zip` and `voices.json`) built by `tools/make_packs.py`.

## What the workflow does

1. Frees disk space and works in `/mnt/work` (a long corpus and its features do not fit on `/`).
2. `git clone` of Fasih-Android at `fasih_ref`.
3. `native/fasih-engine/unit/build_engine.sh`: fetches RHVoice at Fasih's pinned commit with its
   Boost and Sonic submodules and Opus 1.5.2, applies Fasih's patches, and builds the engine, the
   label maker and the unit tools (`fasih-us-*`).
4. Installs `numpy scipy scikit-learn numba pyworld pysptk soundfile soxr`.
5. Prepares the corpus (smoke: espeak-ng; corpus: downloads and unpacks `corpus_url`).
6. `native/fasih-engine/train_premium_voice.sh NAME CORPUS WORKDIR LANGUAGE GENDER`.
7. `native/fasih-engine/unit/prune_voice.sh WORKDIR NAME`.
8. `FASIH_ONLY="NAME," FASIH_PREMIUM=WORKDIR/voice/NAME python3 native/fasih-engine/tools/make_packs.py 1.0 OUT`.

## Corpus

`metadata.csv`, one line per recording: `id|text` (Arabic text fully diacritized), and
`wavs/ID.wav`, mono, any sample rate, one speaker. Fasih asks for five hours minimum; ten or more
is better. Pack the corpus as a single archive and host it as a release asset; keep the audio out of
the repository itself.

## Notes

- Free tier only: standard GitHub-hosted runners, no paid or larger runners.
- A public repository gets free Actions minutes. On a public repo the artifacts can be downloaded by
  anyone with a GitHub account, so treat the trained voice as published. Move the workflow to a
  private repository if the voice must stay private (private repos get 2,000 free minutes a month).
- `make_packs.py` writes `dataUrl` entries pointing at the upstream `voices` release; the pack file
  itself is what installs locally. To publish the pack from this repository instead, change `BASE`
  in `tools/make_packs.py` or upload the pack to a release of your own.
