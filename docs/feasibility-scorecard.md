# Odia publishing feasibility scorecard

No model benchmark or native-reader evaluation has been run as part of this implementation. Use this blank scorecard to choose providers with evidence rather than reputation.

## Corpus slices

| Slice | Include | Measure |
| --- | --- | --- |
| Clear speech | Single speaker, quiet room | WER, CER, word timestamp drift |
| Noisy recording | Room noise, clipping, distant microphone | WER, CER, missed speech intervals |
| Regional speech | Sambalpuri plus other locally selected varieties | WER/CER by variety, native reviewer notes |
| Multi-speaker | Conversation and interruptions | attribution and overlap review |
| Mixed language | Odia-English terms, names, numerals | terminology, spelling, normalization |
| Verses and quotations | Sanskrit/Odia quotations and spiritual discourse | exactness and unresolved-word rate |
| Long recordings | 30 minutes to 2 hours | recovery, missing/duplicate intervals, total cost |

## Per-provider record

| Model/version | Corpus version | WER | CER | Timestamp error | Reviewer readability (1–5) | Teaching coverage | Unsupported claims | Cost | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| — | — | — | — | — | — | — | — | — | — |

Report metrics by slice and retain audio consent/rights records. Do not fill this table with vendor claims. The proposed brief targets—100% interval accounting, ≥98% reviewed meaningful-teaching coverage, zero unsupported claims/sequence violations, zero lost/duplicated chunks, and at least 4/5 native-reader satisfaction—remain acceptance goals, not current results.
