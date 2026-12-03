# Admission guide: implementation status

This is a work list based on the supplied Zimbabwe primary and secondary
admission guide, not a claim that admission is complete. Existing records are
not backfilled with invented information.

| Guide section | Current position and remaining work |
| --- | --- |
| Learner personal information | The form and API require date of birth and nationality for new learners; older records can be completed through Edit details. Names, gender, birthplace, languages and basic contacts can be recorded. Identity numbers, photograph capture and support needs require further protected design. |
| Admission and enrolment | Applications have draft, review, approved and rejected states, an academic year, term, school level and class. Database changes and response preparation are atomic for creation, editing and decisions; a lost connection at commit can still require staff to check the state before retrying. The list includes readable year, term and class names. Approval creates an annual enrolment for the same learner. Reviewers can return applications with a reason; draft placement and existing application details can be edited. Existing direct enrolment is still available and does not require application approval. |
| Guardians | Multiple guardians can be linked to one learner and reused for siblings. Search, creation and basic editing are available. Applications require an active primary guardian with phone and address. Contact preferences, legal status, collection authority and fee-responsibility fields remain. |
| Emergency contact and address | The application accepts emergency contacts with priority, relationship, phones, address and collection authority. The draft editor supports multiple contacts in priority order. Structured address fields remain. |
| Previous school and academics | Transfer applications require a previous-school name. The application form and API record the previous school, grade, transfer reason and academic summary. The draft form clears its guardian acknowledgement after saving, cancellation, or changing the consenting guardian or document version; browser verification is still needed. Structured results, subjects and conditional primary/secondary details remain. |
| Health and support | A separate medical module exists. Admission must not place sensitive health or disability notes in broadly accessible learner fields; a permission-checked referral and consent workflow is still needed. |
| Documents | Application documents use a private directory outside the checkout by default, and permission-checked download and verification endpoints. School-approved requirements can be configured through `ADMISSION_DOCUMENT_RULES`; the default is an empty list. Verification refuses missing files and reports storage errors without marking the document verified. Configure `PRIVATE_ADMISSION_ROOT` outside every web server document root with appropriate filesystem permissions. Synthetic failure handling now cleans up a newly written file when a database save fails, and conservatively retains it on an uncertain commit. Content scanning, orphan review, a policy-management UI, retention rules and a real recovery drill remain. The older learner-document model is separate and has not been replaced. |
| Fees | An authorized user can choose a term fee structure and explicitly create an invoice for the approved enrolment. A linked, active fee-responsible guardian can be recorded. A dedicated fee account and online Paynow checkout are not complete. |
| Boarding and transport | After approval, authorized users can choose a room or route using the existing allocation services. Charging remains separate. Bus, drop-off and authorization details need further work. |
| Consents | Applications record a linked guardian, decision, version and time for enrolment, rules, privacy, medical, media and trip consents. Decisions can be recorded separately as granted or declined. The current editor updates one decision at a time and checks for a stale decision. The school still needs to provide and manage the policy text and versions. |
| Administration | Applications record status, decision maker, decision time and rejection reason, and require a separate approval permission. New edit events preserve changed application field values, previous contacts and previous consents, and the application screen presents these as readable history; events recorded before this update cannot be backfilled. Browser acceptance remains pending. |

Staff create a learner, link a guardian, then create an application on the
learner's page. Submit moves it to review; an authorized approver can approve
and enrol or reject with a reason. Configured document requirements are enforced
at the selected stage; no document types are required by default. This is not
yet the complete nine-stage workflow in the guide.
End-to-end browser testing and school acceptance are outstanding.

The draft form can now save an application before an emergency contact or
consent acknowledgement is available. If staff begin either optional section,
they must complete it before saving; consent records are created only when the
acknowledgement is checked. Required contact, guardian and consent information
is still checked by the server before submission. Browser acceptance is pending.

Homework submissions now default to a private directory outside the checkout.
This installation had no existing submission attachment records or legacy
files at the time of the switch. Other installations with existing files must
copy and verify them before changing `PRIVATE_HOMEWORK_ROOT`; a production-data
recovery drill remains necessary.

## Configuring document requirements

After the school approves its policy, an authorised operator may set
`ADMISSION_DOCUMENT_RULES` as a JSON array in the backend environment. For
example, the following is an illustration only; it is **not** an adopted
school policy:

```dotenv
ADMISSION_DOCUMENT_RULES=[{"document_type":"transfer_letter","admission_type":"transfer","required_at":"submission"},{"document_type":"birth_certificate","school_level":"primary","required_at":"approval","verification_required":true}]
```

`document_type` must be one of the admission upload categories; `school_level`
is `all`, `primary` or `secondary`; `admission_type` is `all`, `new`, `transfer`
or `returning`. The latter two default to `all`. `required_at` must be
`submission` or `approval`; `verification_required` is a Boolean and defaults
to false. The application requires the file to exist, and requires verification
if configured. A submission-stage rule is also checked at approval. Invalid
configuration blocks application writes and decisions rather than silently
ignoring the policy. Users without document-view permission do not receive
document-specific status details. Restart the backend after an authorised
configuration change, and test the chosen rules before use. These rules apply
to the application workflow only; the existing direct-enrolment path does not
enforce them.

This configuration does not provide document retention or malware scanning,
and the default empty list does not mean the school has approved having no
requirements. Rules are read from the current backend environment and are not
versioned or snapshotted on an application. A policy change may therefore
change what an in-review application requires; versioned policy records and an
authorised policy-management workflow remain to be implemented.

Draft-detail and contact editors send the application revision they opened;
the API rejects a stale revision. All draft edits, including bulk contact and
consent replacements, require `expected_revision`. The single-consent action
requires `expected_consent_id` and `expected_consent_revision` (both JSON null
when the decision does not yet exist) and serializes changes to different
decisions. Older clients must supply these values. Direct database updates that
bypass application services do not automatically advance revisions. School
acceptance and coordinated migration and client deployment remain outstanding.
