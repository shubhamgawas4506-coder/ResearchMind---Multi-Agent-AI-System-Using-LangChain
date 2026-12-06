import os

from bson import BSON


class PublicPolicy:

    def __init__(self):

        self.registration = (
            os.getenv("RESEARCH_PUBLIC_REGISTRATION") == "1"
        )

        self.live_public = (
            os.getenv("RESEARCH_LIVE_PUBLIC", "0") == "1"
        )

        self.live_users = {
            name.strip().lower()
            for name in os.getenv(
                "RESEARCH_LIVE_USERS", ""
            ).split(",")
            if name.strip()
        }

        self.demo_global = int(
            os.getenv("RESEARCH_DEMO_GLOBAL_LIMIT", "100")
        )

        self.demo_user = int(
            os.getenv("RESEARCH_DEMO_USER_LIMIT", "10")
        )

        self.report_limit = int(
            os.getenv("RESEARCH_REPORT_LIMIT", "25")
        )

        self.report_bytes = int(
            os.getenv("RESEARCH_REPORT_MAX_BYTES", "262144")
        )

        if min(
            self.demo_global,
            self.demo_user,
            self.report_limit,
            self.report_bytes
        ) < 1:
            raise RuntimeError("Invalid public policy")

    def live_allowed(self, username):

        return bool(
            username
            and username.strip()
            and (
                self.live_public
                or username.lower() in self.live_users
            )
        )

    def report_fits(self, payload):

        return len(BSON.encode(payload)) <= self.report_bytes
