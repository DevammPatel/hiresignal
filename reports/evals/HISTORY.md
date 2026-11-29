# Extractor evaluation history

Ground truth = structured pay ranges published by the ATS (Greenhouse `pay_input_ranges`,
Ashby `compensation`, Lever `salaryRange`) for the *same* postings whose text we parse.
Match = currency equal and both ends within ±2%.

| extractor | precision | recall (amount stated in text) | currency errors | change |
|---|---|---|---|---|
| 2026.11.27-3 | 93.4% | 92.6% | 423 | baseline regex parser |
| 2026.11.27-4 | **98.8%** | **97.9%** | 4 | explicit ISO codes beat symbols; bare `$`/`¥` resolved from posting country (CA→CAD, AU→AUD, SG→SGD, CN→CNY) |

Remaining mismatches are mostly *label disagreements*, not parser bugs: e.g. text states OTE
(base + bonus at 100% target) while the ATS field holds base pay only.
