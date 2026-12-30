# Product requirements

[Home](../README.en.md) · [中文](requirements.md)

## Goals and scope

Users create profiles from their own handwriting or authorized samples and render supplied text as a reviewable, paginated manuscript. The system preserves the wording without translation or editing. Each of the five languages requires separate samples. Detection may suggest a language, subject to user confirmation. Signature replication and identity authentication are out of scope.

## A complete workflow

1. Create a “Chinese / everyday notes” profile. Choose photos, scans or a writing template. Keep the originals and preview shadow removal, deskewing and cropping.
2. Correct the transcription against the original, merge incorrectly split lines and exclude marginalia, damage and other writers' marks. Unconfirmed regions stay out of training.
3. Review gaps in structural coverage and the purpose of each prompt. Skip extra writing to preview a trial result.
4. Enter new text, assign a language and profile to each passage, and preview line and page breaks. The system flags missing profiles, unsupported symbols and suspected errors.
5. Regenerate one line, lock satisfactory passages and adjust paper size and margins. Review the content before exporting individual PNG pages or a multipage PDF marked as synthetic handwriting.
6. Add genuine samples to create a new version. Compare versions on the same passage, then activate or roll back.

## Priorities and acceptance examples

| Priority | Scenario | Observable result |
| --- | --- | --- |
| P0 | A writer creates two Chinese styles | Switching keeps the text intact and separates samples and versions |
| P0 | English occurs with only a Chinese profile available | Highlight the gap and allow draft saving. Block full personalized export until resolved |
| P0 | A Japanese passage contains only kanji | Honor the Japanese selection even when glyphs also occur in Chinese |
| P0 | Three pages contain Arabic, digits and parentheses | Preserve traceable source order without repeated, missing or clipped lines |
| P0 | Disconnect after installing required resources | Import, learning, layout and export all run locally |
| P1 | Regenerate a repeated sentence | Allow natural variation and preserve locked passages |
| P1 | Switch Chinese or Japanese to vertical layout | Preview column order, punctuation and page boundaries and locate anomalies |

P0 covers the first complete workflow. P1 follows during 1.0 validation. SVG, playback and device control are later experiments.

## Failures and privacy

Keep unclear images available for correction. Show suspected differences from the original for retry or manual confirmation. Never silently drop characters, substitute someone else's handwriting or upload materials. Before deleting a profile, list affected samples, models, versions and caches. Explain that independent exports remain.

## Questions for testing

How much writing lets users recognize their own hand? Which languages need full-line references? How long do learning and preview take on ordinary computers? Use [evaluation results, Chinese](benchmark.md) to set defaults.
