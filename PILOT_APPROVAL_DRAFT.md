# HelpFlare pilot approval request — draft

**Status:** Technical review accepted in principle on 15 November 2026, subject to required verification. Supervisor/department approval is pending; participant recruitment and pilot data collection are not authorized.

## Request

Approval is requested to run a small, read-only evaluation of HelpFlare's current support-program matching on voluntarily contributed, de-identified user descriptions. The evaluation will measure whether the app surfaces useful public-program leads. It will not determine eligibility, submit applications, train a model, or change live recommendations.

## Technical review record

- Review role: Senior Developer / Technical Reviewer
- Decision supplied by the project owner: **Accepted in principle**, subject to implementing and verifying the mandatory conditions below.
- Existing recommendation behavior is to remain frozen throughout any pilot; changes made before a pilot require a fresh catalogue/matcher snapshot.
- This technical acceptance is not supervisor/department approval and does not authorize recruitment or data collection.

### Mandatory conditions and current status

| Condition | Status |
|---|---|
| Evaluator reads the production catalogue without writing to it | Verified: evaluator uses a catalogue `SELECT`; production SQLite checksum was unchanged after reading all four entries. |
| Matcher and catalogue are checked against the frozen snapshot | Implemented and tested: exact catalogue comparison and required source checksums run before the pilot CSV is read. |
| Frozen source checksums and catalogue version are recorded | Checksums and catalogue version are in `nlp_pilot_freeze.json`; evaluator computes matcher/catalogue IDs for pilot output. Files are in local Git history only; no remote backup is configured. Completed/reviewer CSVs are excluded. |
| Sensitive descriptions are not printed in evaluator output | Automated code path reports opaque IDs and does not echo invalid labels. Common email, Indian phone, Aadhaar, and PAN patterns in pilot free-text are rejected; this is not complete PII detection. Deployment log destinations still need review. |
| Evaluation CSV shape, consent, de-identification, labels, and reviewer codes are validated | Implemented and tested, including bounded text fields, consent/de-identification attestations, distinct reviewer IDs, exact labels, adjudication, and common direct-identifier patterns. Consent and true de-identification remain human checks. |
| Reviewer independence and access restrictions | Distinct reviewer codes are enforced; blind review is not machine-verifiable. Current Windows ACLs include many inherited Modify grants, so approved restricted storage/access is **not verified**. |
| Deletion and withdrawal procedures | Pending: retention date, withdrawal contact/process, storage provider, and deletion behavior must be confirmed. Secure deletion cannot be claimed until the storage medium and backups are addressed. |
| Reports expose no participant descriptions or identifiers | Code path reports aggregate metrics and opaque case IDs only; mismatch labels can still carry context. Do not distribute reports outside the approved restricted location. |
| Failed privacy or freeze checks stop pilot evaluation | Unit tests verify consent/de-identification, checksum and gate failures. NCS human review and supervisor approval remain pending and stop pilot execution. |
| Backup and restore | Temporary SQLite backup/restore behavior is covered by a synthetic test. Production MySQL backup/restore and operational recovery are not verified. |
| End-to-end browser and deployment logs | Automated API/auth tests pass. Live browser access and production log destinations were not available for verification. |

**Verification run:** 37 automated tests passed on 15 November 2026. The local SQLite catalogue contains four published entries and matches the freeze; the pilot gate correctly stops because NCS human verification is pending. Python source compilation also passed.

The status table is an engineering work record, not evidence of supervisor approval. Any item marked pending must be completed before pilot execution.

The pilot gate's approval and NCS review fields are local declarations in the freeze JSON, not signed credentials. They prevent accidental runs with pending status or changed files; they are not tamper-proof evidence. The Git repository has no remote backup. Restrict write access to the project and freeze file, and retain the completed signed approval separately in an approved restricted location before any pilot.

The current catalogue includes ePASS, Cheyutha, PMAY-U 2.0, and National Career Service (NCS). NCS is a newly added employment and career-service lead. A technical desk recheck on 15 November 2026 confirmed that the [official NCS portal](https://www.ncs.gov.in/) describes job search, job matching, career content, counselling, job-fair information, and an AI Resume Builder. The [official job-seeker FAQ](https://www.ncs.gov.in/job-seeker/_layouts/15/ncsp/faqs.aspx) says registration, job applications, and interview processing are free; it notes counselling may be charged up to ₹200. The current HelpFlare wording makes only the scoped free-service claim and warns users not to pay recruitment fees. Existing automated checks cover job/resume and job-fair matching; an unrelated-need regression test is included. This is technical evidence only: an independent human reviewer must still complete the checklist below before NCS can be admitted as a human-reviewed evaluation label.

This technical desk recheck does not replace independent human review of the catalogue wording, user usefulness, or match quality.

### NCS entry review checklist — human reviewer to complete

- [ ] Job search, job matching, career guidance, and job-fair services are described accurately.
- [ ] The AI Resume Builder direction is clear and accurately points users to the official NCS site/mobile app.
- [ ] The free-service statement is limited to what NCS confirms; the no-recruitment-fee warning is clear.
- [ ] The entry does not imply guaranteed placement or eligibility.
- [ ] Try representative descriptions (job search, resume help, job fair) and check that NCS appears when relevant without displacing unrelated support leads.
- Reviewer code: **[code]**; decision: **[accept / revise / reject]**; date: **[date]**; notes: **[non-identifying notes]**

## Proposed procedure

1. Recruit only the participant group and sample size approved by the supervisor: **[define population and target sample size]**.
2. Provide the approved consent statement before participation. Participation is optional; declining will not affect access to services.
3. Collect only a short description of the support need and a broad region. Remove names, exact addresses, phone numbers, email addresses, government identifiers, and other identifying details before a case enters the evaluation file. Omit any description that cannot be safely de-identified.
4. Store the completed CSV in an access-restricted location approved by the supervisor, outside the HelpFlare project folder. Store consent records separately from case descriptions.
5. Have two reviewers independently label each case using the published catalogue. Reviewers will not see each other's labels or the matcher output. A third reviewer will adjudicate disagreements.
6. Run the read-only evaluator against a frozen matcher and catalogue. Report aggregate metrics and opaque case IDs only; do not publish raw descriptions or identifiable mismatch details.
7. Delete the evaluation CSV and any working copies by the approved retention date.

## Data and safeguards

- Evaluation fields: opaque case ID, broad region, de-identified short description, consent/de-identification attestations, reviewer labels and rationales, reviewer codes, and adjudication fields when needed.
- No participant descriptions are written to the application database by this evaluation workflow.
- The current candidate code/catalogue snapshot is recorded in `nlp_pilot_freeze.json`. Refresh it if either changes before collection.
- The evaluator cannot verify consent, de-identification, reviewer independence, or sample representativeness. Those remain human responsibilities.
- Results are exploratory and limited to the approved sample and catalogue version. They do not establish general accuracy or eligibility.

## Decisions required before recruitment

- Approving supervisor/department: **[name or office]**
- Approved participant group and recruitment method: **[details]**
- Approved sample size and collection period: **[details]**
- Approved storage location and access list: **[details]**
- Retention/deletion date: **[date]**
- Withdrawal cutoff, contact, and process: **[details]**
- Approved consent wording and any required institutional review: **[details]**

## Consent wording for review

> We are evaluating whether HelpFlare surfaces useful public support-program leads from a short description. HelpFlare is a student project; it does not decide eligibility or replace advice from the program issuer. Taking part is optional and declining will not affect access to services. If you agree, we will use a short description of your situation and a broad region for this evaluation. Please do not include names, exact addresses, phone numbers, email addresses, government or case numbers, or other identifying details. The de-identified description will be reviewed by two project reviewers. The evaluation file will be stored in **[approved restricted location]** and deleted by **[approved retention date]**. You may skip a question or withdraw until **[approved withdrawal cutoff]** by contacting **[approved contact/process]**.

This wording must be approved and completed before use. Do not promise confidentiality, deletion, or withdrawal terms the project cannot deliver.

## Approval record

- Decision: **[Pending / Approved / Revisions required / Not approved]**
- Conditions or revisions: **[List conditions or enter “None”]**
- Approver name and role: **[name and title]**
- Decision date: **[date]**
- Evidence that required conditions are met: **[details or link]**

Do not recruit participants or collect pilot data until the decision is recorded as approved and all stated conditions are met.
