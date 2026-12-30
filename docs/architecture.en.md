# System architecture

[Home](../README.en.md) · [中文](architecture.md)

## Design constraints

Share image processing, layout, scheduling and evaluation. Isolate personal profiles by writer, language, style and version. Script modules describe glyphs and composition. Language configurations select modules, segmentation and profiles. Japanese kanji and Chinese characters may share structural knowledge. Personal samples stay separate.

## Two processing paths

```mermaid
flowchart TD
  A[Original manuscript] --> B[Deskew and split lines]
  B --> C[Recognize and review]
  C --> D[Check coverage and learn]
  D --> E[(Versioned profiles)]
  F[Supplied text] --> G[Confirm language and segment]
  G --> H[Match profiles and flag gaps]
  E --> H
  H --> I[Measure and wrap]
  I --> J[Generate lines]
  J --> K[Check content and paginate]
  K --> L[Preview and export]
```

Learning preserves image coordinates and corrections. Generation reads only selected profile snapshots. When a profile is missing, return the source span and wait for selection or additional samples.

## Data exchanged between modules

| Object | Required information | Constraint |
| --- | --- | --- |
| Sample | Source, crop, corrected text, language, authorization | Use only confirmed genuine samples with valid permission |
| Profile | Writer, language, style, version, sample list, model dependencies | Updates create versions and allow rollback |
| TextRun | Source span, language, script, direction, profile reference | Map logical order to display positions |
| InkLine | Source span, bounds, baseline, image or trajectory, random seed | Mark trajectories as measured or inferred |
| Page | Paper, margins, line positions, review status | Assign each passage once and trace it to the source |

## Plugins and models

Language plugins analyze writing units, propose prompts, measure widths, generate and check output. The engine preserves text, resolves bidirectional layout, paginates and exports. Recompute Arabic joining forms after breaking lines. When a generated line overflows, retry from a legal break point within a fixed retry limit, then ask for manual adjustment.

Compare a shared base with language adapters against independent models. For personalization, compare direct conditioning on references, style embeddings and lightweight fine-tuning. Use content errors, writer resemblance, storage and local latency at equal sample budgets.

The image path accepts scans directly. The trajectory path records pen down, movement, pen up and optional time, pressure and tilt. Scans cannot uniquely determine these dynamics. Keep both representations until experiments justify a common trajectory format.

## Reproducibility and deletion

Record model versions, profile references, layout settings and seeds per run. Reuse rendered locked lines during local revisions. Store originals and derived caches locally and omit body text from logs by default. Follow dependencies during deletion and report cleanup failures.

## Open decisions

Test whether sharing models harms joins in individual languages and how line generation can preserve style across pages. See [language support](languages.en.md) and the [roadmap](roadmap.en.md).
