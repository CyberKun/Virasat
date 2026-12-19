# Andaaz Se demo budget

Target under $10 of gross AWS usage for the entire judging window. Keep $15
of the reported $25 untouched. This is a proposed budget, not an account limit
or a deployment. No live AWS integration is enabled by this document.

The [Winter Hacks brief](https://www.wemakedevs.org/aws/winter) lists
Transcribe, Strands Agents and S3 for this idea. The prize rule permits
AWS open-source projects or AWS services. Prioritize the timing of actions,
source quotes and useful cooking cues over the number of services.

## Proposed flow

1. Keep the public walkthrough static. Gate live uploads behind a restricted
   demo session with one active job, a global minutes quota and no automatic
   retries. Keep browser-only cookbook storage. Require explicit consent for
   cloud processing. Use licensed demo media for the first test.
2. Use a private S3 bucket with public access blocked, short-lived signed
   uploads, randomized keys and server-side size validation. Delete inputs
   and transcripts after processing. Add expiry as a backstop, including
   unfinished multipart uploads. Keep logs free of signed URLs and media.
3. Compare Amazon Transcribe batch output against Whisper and IndicConformer
   on the same English, Hindi and mixed-language examples. Score word errors,
   matched quantities, time offsets and omissions. Compare the transcript
   against human references. Keep uncertain gestures as questions. The
   [language list](https://docs.aws.amazon.com/transcribe/latest/dg/supported-languages.html)
   includes hi-IN and en-IN. Mixed-language accuracy needs measurement.
4. Feed timestamped words into the existing evidence logic. Strands coordinates
   observation, composition, review and photo checks. Vision requires a model
   and compute budget separate from Transcribe. The local compact runner is
   Windows-specific. Verify a portable backend separately before promising
   live inference on AWS. Keep cloud inference disabled until authorized.

## Mumbai example, before credits

Based on the AWS regional price lists for [Transcribe](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/transcribe/current/ap-south-1/index.json)
and [S3](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonS3/current/ap-south-1/index.json).
Verify again before provisioning. Assume 100 five-minute recordings, one
standard batch transcription per recording, no extras or retries.

| Item | Estimate |
|---|---:|
| 30,000 seconds × $0.0001, APS3-TranscribeAudio | $3.00 |
| S3 Standard, 20 GB for a full month × $0.025 | $0.50 |
| 1,000 PUT and 1,000 GET requests | $0.0054 |
| Subtotal | $3.5054 |

This excludes inference, processing, hosting, networking, logs and taxes.
Reserve at most $4 for model and worker usage and $1.40 for the other services.
That gives an $8.91 planning envelope with about $1.09 headroom. These two
allocations are targets, not measured costs. Reduce the live job count if
the measured costs exceed them. Do not run managed search or idle endpoints.

Before enabling anything, check credit eligibility and expiry. Configure
gross cost alerts excluding credits, enforce quotas before dispatch and
schedule resource teardown. [Budget alerts can lag](https://docs.aws.amazon.com/cost-management/latest/userguide/bcm-lite-use-budget.html).
The first paid pilot should be a single short clip, with usage checked
before expanding access. A static demo must clearly distinguish recorded
evidence from new cloud processing.
