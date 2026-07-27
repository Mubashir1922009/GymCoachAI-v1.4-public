# Contributing

GymCoachAI is in a scholarship-demo release phase and currently has no
open-source license. Opening an issue or pull request does not grant permission
to reuse the project.

Before proposing a change:

1. Do not include real user data, `.env`, credentials, downloaded PDFs,
   databases, vector indexes, logs, or provider responses.
2. Keep public web behavior no-account and stateless unless a reviewed
   authentication/privacy design is part of the change.
3. Add focused regression tests for safety, evidence, privacy, or UI behavior.
4. Run the offline Python and frontend gates in
   `docs/RELEASE_CHECKLIST.md`.
5. Never run the live provider evaluation without explicit quota approval.
6. Explain user-visible behavior, security/privacy impact, and honest
   limitations in the pull request.

Report vulnerabilities through the private process in `SECURITY.md`, not a
public issue.
