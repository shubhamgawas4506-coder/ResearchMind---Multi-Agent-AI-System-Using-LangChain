import os
from urllib.parse import urlsplit


class DeploymentConfig:

    def __init__(self):

        self.public = (
            os.getenv("RESEARCH_PUBLIC_ACCESS") == "1"
        )

        self.origin = os.getenv(
            "RESEARCH_PUBLIC_ORIGIN", ""
        ).rstrip("/")

        self.global_limit = int(
            os.getenv("RESEARCH_GLOBAL_DAILY_LIMIT", "20")
        )

        self.user_limit = int(
            os.getenv("RESEARCH_USER_DAILY_LIMIT", "3")
        )

        if min(self.global_limit, self.user_limit) < 1:
            raise RuntimeError("Invalid research quota")

        self.host = None

        if self.public:

            parsed = urlsplit(self.origin)

            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.path
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
            ):
                raise RuntimeError(
                    "Public deployment requires an HTTPS origin"
                )

            self.host = parsed.hostname

            if os.getenv("RESEARCH_SECURE_COOKIES") != "1":
                raise RuntimeError(
                    "Public deployment requires secure cookies"
                )

            if os.getenv("RESEARCH_MEMORY_BACKEND") != "mongodb":
                raise RuntimeError(
                    "Public deployment requires MongoDB"
                )
