# HelpFlare real-world evaluation pilot

This is a small, read-only evaluation of HelpFlare's current keyword matcher and concept lexicon. It does not train a model, change website or Android recommendations, decide eligibility, or establish general accuracy. Do not start collecting descriptions until the project supervisor or department has approved the participant, consent, storage, and retention plan.

Use [PILOT_APPROVAL_DRAFT.md](PILOT_APPROVAL_DRAFT.md) to prepare that approval request. It is a draft and must be completed and approved before recruitment.

## Participant consent

Use a consent statement approved for your project. At minimum, make clear that:

> We are evaluating whether HelpFlare surfaces useful public support-program leads from a short description. HelpFlare is a student project; it does not decide eligibility or replace advice from the program issuer. Taking part is optional and declining will not affect access to services. If you agree, we will use a short description of your situation and a broad region for this evaluation. Please do not include names, exact addresses, phone numbers, email addresses, government or case numbers, or other identifying details. The de-identified description will be reviewed by two project reviewers. The evaluation file will be stored in a restricted project location and deleted by [approved retention date]. You may skip a question or withdraw until [approved withdrawal cutoff and contact process].

Replace the bracketed retention and withdrawal details and obtain approval before using this wording. Do not promise confidentiality, deletion, or a withdrawal process that the project cannot deliver. Keep any consent record or contact details separately from the pilot CSV, in an approved restricted location. Do not put identity or contact information in the CSV.

## Prepare and review cases

1. Complete the NCS human review and obtain supervisor/department approval before recruitment. At pilot time, the evaluator checks the hashes of `app.py`, `matching.py`, `nlp_experiment.py`, and `nlp_dev_cases.json`, compares the complete published catalogue with `nlp_pilot_freeze.json`, and stops unless the freeze records verified NCS review and approved supervisor status. Refresh the snapshot after any matcher or catalogue changes; never tune on pilot cases.
2. Use only participants who have given the approved consent. Collect the minimum short description needed to judge the support need and a broad state or region. Remove identifying details before a case enters the CSV; if a description cannot be safely de-identified, omit it. Do not collect extra sensitive details that are not necessary for this evaluation.
3. Store completed data in an approved, access-restricted folder **outside** the HelpFlare project directory. Do not use a public/shared folder. The evaluator rejects paths inside the project, and the checked-in CSV is only a blank header template.
4. Give each case an opaque ID such as `RW-0001`. Copy the blank template into two separate reviewer files. Each reviewer works independently, sees the de-identified description and the published catalogue, and does not see the other reviewer's labels, the algorithm output, or the author's expected labels. Ask each reviewer to choose exact published program names separated by semicolons, or `none`, and give a short non-identifying rationale. Use reviewer codes such as `R-01`; do not put names or emails in ID fields.
5. After both reviews are complete and locked, merge the two sets of review columns into one pilot CSV. If the reviewers agree, leave all adjudication columns blank. If they disagree, ask a third reviewer to adjudicate, enter the chosen labels and a short non-identifying rationale, and use a distinct code such as `A-01`. The evaluator scores against the agreed or adjudicated labels and reports the number of cases on which the first two reviewers agreed.
6. Keep the pilot cases out of model or lexicon tuning. If you change the code, aliases, or catalogue based on pilot results, these cases are no longer a holdout for the changed version; collect and independently review a new holdout before making another evaluation claim.

The evaluator checks the CSV shape, opaque case IDs, consent/de-identification attestations, reviewer codes, labels, and adjudication fields. It cannot verify that consent was actually obtained, that text is truly de-identified, that reviewers worked independently, or that the sample represents intended users. Those checks remain the project team's responsibility.

## Run the evaluation

From the HelpFlare project directory, use the same `DATABASE_URL` as the server so evaluation uses the intended published catalogue. With the local SQLite default:

```powershell
python nlp_experiment.py --pilot-csv "C:\approved-private-location\helpflare-pilot.csv"
```

Before opening the pilot CSV, the script verifies frozen source checksums, compares the live published catalogue to the freeze, and requires recorded NCS human verification and supervisor/department approval. It then validates the CSV and reports aggregate metrics, sample size, matcher/catalogue IDs, reviewer agreement, and mismatches by opaque case ID. It reads the catalogue only; it does not save participant descriptions or write evaluation results to the project. The JSON gate is not a cryptographic signature or access-control system; the repository is local and has no remote backup. Preserve the signed approval and snapshot in an approved restricted location. Keep any report or captured terminal output in the approved restricted location; mismatch labels can still reveal sensitive context when combined with other information.

Treat results as exploratory and specific to this sample and catalogue version. They do not establish performance for other regions, languages, user groups, or future program rules, and they do not establish eligibility decisions. Review mismatches with the project supervisor. Do not integrate a trained NLP model or present the matcher as validated from this pilot alone.
