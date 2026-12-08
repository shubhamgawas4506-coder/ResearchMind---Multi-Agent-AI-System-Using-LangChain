# Security policy

The supported deployment interface is FastAPI. Public deployments require HTTPS, secure cookies and MongoDB. Keep keys in environment variables and production data out of test environments.

## Controls

- Passwords use PBKDF2. Session and CSRF tokens use stored digests and same-site cookies. Changing a password or revoking all sessions increments an account version. Sessions authenticated with old credentials cannot become valid under the new version.
- The server verifies the expected host and Origin, applies a content security policy, caps request bodies, and returns validation locations and types without request values.
- Public sign-in abuse controls use global and username buckets in MongoDB. Proxy-provided address headers are not trusted as client identity.
- Public registration fails closed unless both registration and atomic flags are on. Invitations expire after 24 hours, are stored as digests and can be redeemed only once. Administrators are provisioned out of band by a database operator.
- Research reports and assistant histories are filtered by the authenticated account identifier. Permanent deletion includes personal memory, conversations, sessions and owned reports. Access checks and transactional tests cover the hosted code paths with disposable data.
- Shared external providers require operator confirmation of no-billing account settings. External assistant context requires user consent. OpenRouter requests cap price at zero, require zero-data-retention routing and deny data collection.
- Personal OpenRouter keys use AES-256-GCM with owner-scoped authenticated data and a server-provided master key. The UI receives a masked suffix. Automatic routing, account exports and other users' requests never read the personal key.
- The public assistant does not accept arbitrary executable files, run user code, or call external tools.
- The dataset profiler limits upload, archive, row and column sizes. It reads cached spreadsheet values without evaluating formulas, rejects linked and embedded workbook parts, and does not persist datasets.

## Reporting

Report a suspected vulnerability privately to the repository maintainer. Use a disposable local environment to verify a fix. See [Known limitations](KNOWN_LIMITATIONS.md) for deployment and review constraints.
