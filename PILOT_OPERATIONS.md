# HelpFlare pilot operations checklist

This checklist is a preparation guide only. It does not authorize a pilot. The application currently blocks pilot evaluation while the NCS human review or supervisor/department approval remains pending.

## Before any recruitment

1. Have an independent human reviewer complete every NCS checklist item in `PILOT_APPROVAL_DRAFT.md` and record non-identifying notes.
2. Obtain supervisor/department approval for the participant population, recruitment method, sample size, dates, consent language, and any institutional review.
3. Decide and document an approved private storage location, named-access list, retention deadline, withdrawal cutoff/contact, and deletion procedure covering backups.
4. Inspect actual application, WSGI, proxy, and hosting logs to confirm request bodies, credentials, and descriptions are not recorded.
5. Test the backup and restore procedure on the target database type, including MySQL if used.
6. Have two reviewers work independently from separate copies. They must not see matcher predictions, each other's labels, or prior benchmark labels. Use a third reviewer only for adjudication.
7. Use the frozen matcher/catalogue. Any matcher, catalogue, evaluator, or relevant configuration change requires a new snapshot and review.

## Data handling

- Use opaque IDs and broad region only. Do not collect names, exact addresses, contacts, government identifiers, or case numbers.
- The evaluator catches only common direct email/phone/Aadhaar/PAN patterns; it cannot reliably de-identify data. Human reviewers must omit questionable cases.
- Store completed evaluation CSVs and reports outside the repository in the approved location. The evaluator refuses paths inside the project.
- Keep consent records separate from evaluation descriptions.
- Do not place participant descriptions in issue trackers, chat, terminal screenshots, application logs, or Git.
- At the approved deadline, delete working copies and handle backups/withdrawals according to the approved plan. Do not claim secure deletion unless verified for the actual storage medium.

## Run only after approval

Use the same `DATABASE_URL` as the running application. Replace the placeholder path with the institution-approved private file. The freeze gate must pass before any CSV is opened:

```powershell
python nlp_experiment.py --pilot-csv "C:\approved-private-location\helpflare-pilot.csv"
```

Keep generated output only in the approved private location. Report sample size, matcher/catalogue identifiers, metrics, reviewer agreement, and limitations. Results are exploratory and do not establish eligibility or general accuracy.

## Stop conditions

Stop without processing data if approval is absent, the freeze/catalogue check fails, consent/de-identification attestations are missing, access is not restricted, a privacy/logging issue appears, or the reviewers' independent process is compromised. Resolve the issue and obtain any required renewed approval before resuming.
