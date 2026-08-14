"""Application configuration."""

from __future__ import annotations

import os

from dotenv import load_dotenv


load_dotenv()

NEWS_API_KEY = os.getenv("bccafb4b764642a8b40e0d61c5b67981", "")
