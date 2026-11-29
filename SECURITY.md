# Security Policy

The supported deployment interface is FastAPI.

## Security Controls

- PBKDF2 password hashing
- Hashed session tokens
- CSRF protection
- Secure session cookies
- Owner-isolated research storage
- Trusted host and origin validation
- Request size limits
- Authentication rate limits
- Persistent research quotas
- Live user authorization
- Restricted public registration
- Report storage limits

## Known Limitations

Authentication rate limits are process-local.

Report count enforcement assumes a single worker.

Research quotas limit execution attempts rather than
exact external provider token consumption.

Independent penetration testing has not been performed.

Report vulnerabilities privately to the maintainer.
