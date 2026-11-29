# Deployment

ResearchMind supports Docker-based deployment on Render.

## Configuration

Required public deployment settings:

- RESEARCH_PUBLIC_ACCESS=1
- RESEARCH_SECURE_COOKIES=1
- RESEARCH_MEMORY_BACKEND=mongodb
- RESEARCH_PUBLIC_ORIGIN
- MONGODB_URI
- MONGODB_DATABASE

Initially keep:

- RESEARCH_LIVE_ENABLED=0
- RESEARCH_PUBLIC_REGISTRATION=0

Configure approved live users separately.

Store API keys in deployment environment variables.

Never commit the .env file.

## Deployment Checklist

1. Confirm source redistribution rights.
2. Verify GitHub Actions tests.
3. Verify Docker build.
4. Configure Render.
5. Configure MongoDB network access.
6. Verify HTTPS and authentication.
7. Verify demo research and persistence.
8. Perform controlled live AI validation.

Free hosting may introduce cold starts and
resource limitations.
