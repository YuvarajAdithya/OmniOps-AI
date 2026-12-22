# Reviewer packs

Each CSV contains saved synthetic Gemini answers for one language mode. The codes are `en` English, `ta` Tamil, `hi` Hindi, `te` Telugu, `hi-en` Hinglish, `ta-en` Tanglish and `te-en` Tenglish. These answers predate the latest return-policy wording changes.

Give each pack to a fluent reviewer of that language. Open it as UTF-8 in a spreadsheet. Rate naturalness, factual accuracy and citation support from 1 (poor) to 5 (excellent). Use `NA` when a criterion does not apply and leave unreviewed cells blank. Check the source excerpt beside each answer. Record problems and suggested wording in notes. Mixed-language reviewers should assess regional spelling and code switching.

Keep the original answer and case ID intact. Record the reviewer and review date separately. Save a reviewed copy and summarize it from the project folder with

```powershell
python -m scripts.language_review summary evaluation/reviewer-packs/ta-reviewed.csv
```

No human reviews have been completed in these packs. The AI-assisted notes in `../AI_LANGUAGE_REVIEW.md` are preliminary.
