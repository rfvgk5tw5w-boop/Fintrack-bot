import os

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///finance.db")
# Railway/Render kasih url yang diawali "postgres://", SQLAlchemy butuh "postgresql://"
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

TIMEZONE = os.environ.get("TIMEZONE", "Asia/Jakarta")

# Jam laporan otomatis (format 24 jam)
DAILY_REPORT_HOUR = int(os.environ.get("DAILY_REPORT_HOUR", 21))
DAILY_REPORT_MINUTE = int(os.environ.get("DAILY_REPORT_MINUTE", 0))
MONTHLY_REPORT_DAY = int(os.environ.get("MONTHLY_REPORT_DAY", 1))
MONTHLY_REPORT_HOUR = int(os.environ.get("MONTHLY_REPORT_HOUR", 8))
