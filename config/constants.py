"""Hard limits and fixed vocabularies. These are product rules, not tunables."""

MAX_THEMES = 5
TOP_THEMES = 3
MAX_QUOTES = 3
PULSE_MAX_WORDS = 250
FEE_MAX_BULLETS = 6
REQUIRED_OFFICIAL_SOURCES = 2

# Minimum reviews before clustering is attempted at all.
MIN_REVIEWS_FOR_CLUSTERING = 10
# Smallest cluster that may become a theme.
MIN_THEME_SIZE = 3
# Reviews whose similarity to their cluster centroid falls below this are left
# unassigned instead of being forced into a theme.
OUTLIER_SIMILARITY_THRESHOLD = 0.15

# Quotes: complete reviews within this length range (characters). The upper
# bound keeps three verbatim quotes inside the 250-word pulse.
QUOTE_MIN_CHARS = 25
QUOTE_MAX_CHARS = 180

# Priority score weights (analytical priority, not business impact).
PRIORITY_WEIGHTS = {"frequency": 0.40, "negative": 0.30, "recency": 0.15, "severity": 0.15}
RECENCY_DAYS = 14

# Official source policy.
ALLOWED_OFFICIAL_DOMAINS = ("groww.in", "www.groww.in")
EXCLUDED_PATH_PREFIXES = ("/forum", "/community", "/discuss", "/u/", "/user")

EMAIL_SUBJECT_TEMPLATE = "Weekly Product Pulse + Customer Clarification — {date}"
NOTION_DATABASE_NAME = "Groww Weekly Product Pulse"

INSUFFICIENT_EVIDENCE = "insufficient_evidence"

APPROVAL_PENDING = "pending"
APPROVAL_APPROVED = "approved"
APPROVAL_REJECTED = "rejected"
APPROVAL_SUPERSEDED = "superseded"

ACTION_NOTION = "notion"
ACTION_GMAIL = "gmail"
ACTION_SUCCEEDED = "succeeded"
ACTION_FAILED = "failed"
ACTION_NOT_STARTED = "not_started"
ACTION_IN_PROGRESS = "in_progress"
