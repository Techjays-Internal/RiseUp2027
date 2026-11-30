"""Builds the Gmail, Docs and Calendar API clients (the only place that calls discovery.build)."""
from googleapiclient.discovery import build


def build_gmail_service(credentials):
    return build("gmail", "v1", credentials=credentials, cache_discovery=False)


def build_docs_service(credentials):
    return build("docs", "v1", credentials=credentials, cache_discovery=False)


def read_profile_email(gmail_service) -> str:
    """The address Gmail itself reports for the signed-in account."""
    profile = gmail_service.users().getProfile(userId="me").execute()
    return profile["emailAddress"]


def profile_email(credentials) -> str:
    """Default ``profile_email`` callable: build the Gmail client and read its profile."""
    return read_profile_email(build_gmail_service(credentials))


def build_calendar_service(credentials):
    return build("calendar", "v3", credentials=credentials, cache_discovery=False)
