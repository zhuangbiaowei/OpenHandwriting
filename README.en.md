# OpenHandwriting

English · [中文](README.md)

Write a new article in your own hand. Upload a few pages of old notes or write a short passage from a prompt. The system will learn habits such as letter shapes, joins and line spacing, then lay out your text as a handwritten document.

**Early prototype.** Manage local profiles, preprocess and segment scans or photos, print sampling worksheets in five languages, capture and replay pen strokes, review transcriptions with revision history, browse samples, measure character coverage against templates or custom text, and validate, import and export OH-001 datasets. Handwriting generation and trained models are pending. The license remains undecided.

[Local development guide, Chinese](docs/development.md) · [Dataset exchange, Chinese](docs/dataset-exchange.md) · FastAPI, SQLite, Vue 3, TypeScript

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
