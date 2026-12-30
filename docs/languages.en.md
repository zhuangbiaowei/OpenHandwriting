# Support for five languages

[Home](../README.en.md) · [中文](languages.md)

## Profile selection

Users specify the language. Text analysis helps identify scripts. Kanji, hiragana and katakana together form Japanese samples. A Chinese profile cannot fill gaps in a Japanese profile. Prefer digits and punctuation from the surrounding language. Users may explicitly select their own separately collected symbol profile.

## Initial sampling experiments

These budgets are experimental. The first tier enables a trial, and the second measures the benefit of more writing. Neither guarantees quality. Record total volume and distinct coverage.

| Language | Trial | Expanded | Coverage priorities |
| --- | --- | --- | --- |
| Chinese | 100 characters | 300–500 characters | Standalone, side-by-side, stacked and enclosing structures, common components |
| English | 50 words | 150–300 words | Case, ascenders, descenders, joins, abbreviations |
| Japanese | 200 characters | 500–800 characters | Both kana sets, voicing marks, small kana, kanji and mixed text |
| Korean | 100 syllable blocks | 300–500 syllable blocks | Initials, vowels, optional finals and compound vowels |
| Arabic | 50 words | 150–300 words | Contextual positions, breaks in joining, dots and diacritics |

## First regression case per language

| Language | Test sentence | Review focus |
| --- | --- | --- |
| Chinese | 春风又绿江南岸，明月何时照我还？ | Compare unseen characters with familiar components and inspect vertical punctuation |
| English | I'll meet Jill at 5:30. | Check uppercase I, lowercase l, the apostrophe and adjacent letters |
| Japanese | きょう、コーヒーを一杯飲んだ。 | Check small kana, vowel length marks and relative kana and kanji size |
| Korean | 오늘은 책을 읽고 집에 갔다. | Check final consonants, consonant clusters and word spaces |
| Arabic | وصل القطار الساعة 10:25 (اليوم). | Check joins, internal digit order and parentheses |

## Mixed text and direction

Test language boundaries with “今天讨论 OpenHandwriting，明天讨论「手書き」。” Add the Korean and Arabic cases as separate paragraphs on the same page. Assign profiles by span and ensure direction changes preserve the source. Remove the English profile and regenerate. Only affected spans should be flagged.

Start with horizontal layout for all five languages. Add vertical columns ordered right to left for Chinese and Japanese. Arabic paragraphs use a right-to-left base direction. Resolve embedded numbers and Latin spans with bidirectional rules. Never reverse the whole string.

## Adding a language

Contributors should provide sampling rules, legal break points, direction, at least one counterexample, documentation of data permissions and native-speaker reviews. Pass single-language tests before mixed-text regression.
