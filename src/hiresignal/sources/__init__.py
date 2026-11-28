from hiresignal.sources.ats import SOURCES as _ATS
from hiresignal.sources.hackernews import HackerNewsWhoIsHiring

SOURCES = {**_ATS, "hackernews": HackerNewsWhoIsHiring()}

__all__ = ["SOURCES"]
