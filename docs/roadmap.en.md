# Development roadmap

[Home](../README.en.md) · [中文](roadmap.md)

Validation includes all five languages from the first round. Progress depends on evidence. No release date is committed. All stages are planned.

| Stage | Work | Completion evidence |
| --- | --- | --- |
| M0 Data preparation | Check permissions for all five languages, design templates and freeze reference and test pages | Usable samples, review records and a native-speaker review plan per language |
| M1 Feasibility | Compare sample rearrangement, unit generation and full-line generation at two budgets | Per-language failures, resemblance and resource reports, with reasons for reproduction gaps |
| M2 Single-language prototype | Connect import, correction, extra samples, learning, preview and export | Each language completes an unseen passage independently, with updates and rollback |
| M3 Mixed and long text | Add bidirectional layout, vertical Chinese and Japanese, pagination and local revision | Pass a three-page mixed test, locate missing profiles and preserve locked content |
| M4 Release candidate | Retest offline, verify deletion, review licenses and prepare contribution guidance | Independent reports meet frozen criteria for all five languages, with clear scope and known limitations |

## Decisions after the first round

- If unit generation is more accurate and full lines look more natural, compare the costs of per-language choices and a hybrid approach.
- If more samples offer little benefit, check transcription errors and structural coverage before expanding the budget.
- If a language lacks authorized training data, organize collection with permission and track its progress separately. Retain other languages' results.
- If local resources fall short, record bottlenecks and test smaller models and line processing first. Never move work to the cloud without consent.

## Beyond 1.0

Candidates include a sixth language plugin, SVG, writing playback, mathematical expressions and physical writing devices. Track time, samples and core changes required for a new language to test plugin boundaries. Cross-language inference of personal handwriting is outside the plan.

See [requirements](requirements.en.md), [architecture](architecture.en.md) and [evaluation, Chinese](benchmark.md).
