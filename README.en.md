# OpenHandwriting

English · [中文](README.md)

Write a new article in your own hand. Upload a few pages of old notes or write a short passage from a prompt. The system will learn habits such as letter shapes, joins and line spacing, then lay out your text as a handwritten document.

**Early prototype.** Manage local profiles, preprocess and segment scans or photos, print sampling worksheets in five languages, capture and replay pen strokes, review transcriptions with revision history, browse samples, measure character coverage against templates or custom text, and validate, import and export OH-001 datasets. The [experimental compositor](docs/generation.md) reuses confirmed samples to write short texts. No trained generative model is included.

This release adds dataset conversion, a five-language pilot kit, local OCR and line suggestions, and targeted practice sheets. See the [changelog](CHANGELOG.md).

[Local development guide, Chinese](docs/development.md) · [Dataset exchange, Chinese](docs/dataset-exchange.md) · FastAPI, SQLite, Vue 3, TypeScript

## Studio v0.2.0 quick start

On Linux or macOS, install Python 3.12, SQLite 3.35+, Node.js 22.12+ and npm. Run `./start.sh` from the repository root and open <http://127.0.0.1:8000/>. The first build needs internet access. Subsequent launches can run offline. Press Ctrl+C to stop.

The interface is in Chinese. Create a writer and a language profile, upload a JPEG or PNG under 手稿原件, confirm the transcription in 文字校对 and open 样本与覆盖率 to inspect coverage.

Alternatively, run `docker compose up --build` and stop with `docker compose down`. Docker uses a separate studio-data volume. It does not read native profiles automatically. Adding `-v` to the shutdown command deletes the volume.

Before upgrading, stop Studio and back up .local or your custom OH_DATA_DIR outside the repository. Reuse the same directory to keep your profiles. Storage and backups are unencrypted. Keep this unauthenticated service local.

The code uses the [Apache License 2.0](LICENSE). Manuscripts, strokes and exported datasets require separate permissions. Check full source images and metadata before sharing.

## What the first release aims to do

We plan to support Chinese, English, Japanese, Korean and Arabic. Users supply handwriting for each language. One writer can keep separate Chinese profiles for quick notes and careful writing, or preserve versions from different periods.

For example, a writer uploads Chinese meeting notes and English class notes, then enters “周五讨论 OpenHandwriting 1.0”. The system confirms the sources for Chinese, English, digits and punctuation before preview and review. If English samples are missing, it highlights the English span and asks for more writing. It will never infer personal English handwriting from Chinese samples.

Initial priorities are local processing, pagination, natural variation in repeated characters, and PNG and PDF export. Vector output, animation and physical devices depend on trajectory experiments.

## Reading guide

[OH-001 data specification and validation guide, Chinese](docs/data-specification.md)

| Question | Document |
| --- | --- |
| How does a manuscript become a new document? | [Requirements](docs/requirements.en.md) |
| Which methods could we reproduce? | [Research review, Chinese](docs/research.md) |
| Which components can we share? | [Architecture](docs/architecture.en.md) |
| How will each language work? | [Language support](docs/languages.en.md) |
| How do we collect, authorize and split data? | [Datasets and sampling, Chinese](docs/datasets.md) |
| How do we measure accuracy and resemblance? | [Evaluation, Chinese](docs/benchmark.md) |
| What should we test first? | [Roadmap](docs/roadmap.en.md) |

## Contributing

We welcome test sentences cleared for public use, layout rules, dataset licensing notes and reproducible model comparisons. For a new language, include a typical sentence, a difficult counterexample and a native-speaker review method. Keep private manuscripts, signatures and personal models out of public repositories.

[Local dataset conversion and five source examples (Chinese)](docs/public-datasets.md)

[Optional local OCR with Tesseract 5 and manual review (Chinese guide)](docs/development.md#oh-013-本地-ocr-和辅助切分)

[Targeted practice suggestions and printable A4 sheets (Chinese guide)](docs/development.md#oh-014-智能补充采样)

[OH-016 reproducible five-language benchmark (Chinese guide)](docs/benchmark.md#oh-016-本地复现实验)

[OH-017 unseen Chinese and Korean glyph experiment (Chinese guide)](docs/glyph.md)
