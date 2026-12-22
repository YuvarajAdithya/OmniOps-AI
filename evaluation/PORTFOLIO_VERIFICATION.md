# Portfolio verification

## Local release checks

- The offline customer-to-support workflow passed five steps using a temporary SQLite database and in-process FastAPI requests.
- A temporary browser preview showed the customer workspace, a cited order answer, the specialist trace and the synthetic order evidence dialog.
- The first extracted project archive passed the offline workflow using the existing Python environment. The archive includes a file manifest and excludes the local environment file, database files and virtual environment.
- The latest focused language and review run passed 23 tests. The fresh Gemini-configured language check completed 14 synthetic cases. See `LIVE_LANGUAGE_CHECK.md` for the scope of those results.

## Release boundaries

The preview used offline synthetic data. The browser check covered the customer order answer and evidence dialog. The support workflow was verified through the API client. The final archive does not include installed dependencies, local credentials or a running server. Install dependencies on the destination computer using the setup instructions in `README.md`.

The Word report was generated successfully. Page rendering could not be checked because LibreOffice was unavailable in this environment. Open the report in Word to confirm pagination before publishing.

Independent native-speaker approval and Cloud Run deployment remain pending. Cloud services can incur charges. No cloud deployment was performed.
