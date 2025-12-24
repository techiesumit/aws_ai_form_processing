S3 upload 
  ↓
Textract extract (StartDocumentAnalysis)
  ↓
Bedrock agent review (flags low confidence, suggests fixes)
  ↓
  ├─→ If AUTO_APPROVE: Validate against DB → Call external API → Claim APPROVED/REJECTED
  │
  └─→ If NEEDS_HUMAN or VALIDATION_FAILED:
        ├─ Store form metadata + Textract JSON + Bedrock review + validation errors
        │  in FailedClaims table with root cause
        ├─ Insert AI-readable summary for CS bot / support agent
        ├─ Send email/SMS to member notifying they need to take action
        ├─ Generate PDF letter with form details + reason for failure
        ├─ Look up member address (from MemberAddress table)
        └─ Schedule postal mail / queue document for delivery
