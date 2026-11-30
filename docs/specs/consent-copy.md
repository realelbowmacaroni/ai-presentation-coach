# Consent and retention copy (task 1.D1, issue #15)

Final wording for the consent screen (`docs/specs/blockers.md`, item 3). The strings live in `app/config/thresholds.yaml` under `copy.consent` (tracked by `config_hash`); the UI reads them from config. Version id: `consent-v1`.

| Key | Covers | Text |
|---|---|---|
| `title` | heading | Consent and storage |
| `acknowledge` | consent checkbox | I have consent from the person recorded. |
| `egress` | (a) optional third-party egress | Optional: your transcript and metric summaries can go to an AI text model you supply a key for, and audio can go to an outside filler-detection service. Both are off in Metrics only. |
| `metrics_only_label` | (b) toggle label | Metrics only (no outside services) |
| `metrics_only_detail` | (b) toggle detail | One click turns off all third-party sending. The report shows measurements only. |
| `auto_delete` | (c) retention | By default, raw video and audio are deleted after local feature extraction. Your report and measurements stay only until you close the app. To keep a copy, use Save as PDF or Download JSON on the report page. |
| `bans` | (d) section 4.6 bans | No face recognition. / No identity tracking. / No demographic inference. / No emotion inference. / No opaque word-score ratings (LIWC-style). / No leaderboards comparing users. |
| `no_claims` | profile, not grade | This is a descriptive profile, not a grade. No overall score is given. |

Word count: 115 words in total across all strings (version id excluded). Limit: under 200.

## Mapping for the API (integrator #9 / route owner)

`GET /api/consent` should return the `copy.consent` mapping with snake_case keys converted to the camelCase fields of `ConsentCopy` in `app/frontend/app/consent/copy.ts`:

| YAML key | `ConsentCopy` field |
|---|---|
| `version` | `version` |
| `title` | `title` |
| `acknowledge` | `acknowledge` |
| `egress` | `egress` |
| `metrics_only_label` | `metricsOnlyLabel` |
| `metrics_only_detail` | `metricsOnlyDetail` |
| `auto_delete` | `autoDelete` |
| `bans` (list of strings) | `bans` |
| `no_claims` | `noClaims` |

`POST /api/consent` records the shown `version` with `metrics_only`.
