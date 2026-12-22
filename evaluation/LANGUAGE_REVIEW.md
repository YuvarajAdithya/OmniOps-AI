# Human language review

An [AI-assisted preliminary review](AI_LANGUAGE_REVIEW.md) is available. It has no native-speaker sign-off.

The returned [Gemini review](GEMINI_REVIEW.md) records AI ratings and the local changes made from its feedback.

`language-review-with-evidence.csv` contains all 34 saved synthetic answers from `final-gemini.json`, including four Telugu-English examples and their cited excerpts. `language-review.csv` is the earlier worksheet. `tenglish-offline-review.csv` contains four Telugu-English answers from `final-sqlite-offline.json`. Keep offline and Gemini results separate. No new model calls are made by the review tool.

Open the CSV in a spreadsheet with UTF-8 support. Ask fluent speakers to review the relevant language rows. For mixed languages, assess whether the code switching sounds natural to the intended audience.

Rate each applicable column from 1 (poor) to 5 (excellent). Use `NA` when a column does not apply, such as citation support for a handoff without sources. Leave unreviewed cells blank. Check factual accuracy and citation support against `data/policies.json` and `data/orders.csv`. Record disagreements or unsupported claims in notes. Keep the original answer and case ID unchanged.

From the project folder, summarize the completed worksheet with

```powershell
python -m scripts.language_review summary evaluation/language-review-with-evidence.csv
python -m scripts.language_review summary evaluation/tenglish-offline-review.csv
```

Counts and means include only rated cells. A missing mean indicates no ratings. For another saved report, export to a new filename with

```powershell
python -m scripts.language_review export --report evaluation/final-gemini.json --output evaluation/new-language-review.csv
```

The exporter refuses to overwrite an existing worksheet. These reviews are a small sample and do not establish production language quality.

To select one language when exporting, add `--language te-en` (or another language code). The output contains only matching rows.
