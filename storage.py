"""
Simple JSON-based storage for user topics and chat settings.
"""

import json
import logging
import os
from typing import Dict, List

logger = logging.getLogger(__name__)

STORAGE_FILE = "user_data.json"


def _load_data() -> Dict:
    if not os.path.exists(STORAGE_FILE):
        return {}
    try:
        with open(STORAGE_FILE, "r") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError) as e:
        logger.error("Error loading storage: %s", e)
        return {}


def _save_data(data: Dict) -> None:
    try:
        with open(STORAGE_FILE, "w") as f:
            json.dump(data, f, indent=2)
    except IOError as e:
        logger.error("Error saving storage: %s", e)


def get_topics(chat_id: int) -> List[str]:
    data = _load_data()
    return data.get(str(chat_id), {}).get("topics", [])


def add_topic(chat_id: int, topic: str) -> bool:
    """Returns True if topic was added, False if it already existed."""
    data = _load_data()
    key = str(chat_id)
    if key not in data:
        data[key] = {"topics": []}
    topic_lower = topic.lower().strip()
    existing = [t.lower() for t in data[key]["topics"]]
    if topic_lower in existing:
        return False
    data[key]["topics"].append(topic.strip())
    _save_data(data)
    return True


def remove_topic(chat_id: int, topic: str) -> bool:
    """Returns True if topic was removed, False if it didn't exist."""
    data = _load_data()
    key = str(chat_id)
    if key not in data:
        return False
    topics = data[key].get("topics", [])
    topic_lower = topic.lower().strip()
    new_topics = [t for t in topics if t.lower() != topic_lower]
    if len(new_topics) == len(topics):
        return False
    data[key]["topics"] = new_topics
    _save_data(data)
    return True


def get_all_chat_ids() -> List[int]:
    """Returns all chat IDs that have topics configured."""
    data = _load_data()
    return [
        int(chat_id)
        for chat_id, chat_data in data.items()
        if chat_data.get("topics")
    ]


def get_user_profile(chat_id: int) -> str:
    """Returns the user's personal profile text for personalized DMs."""
    data = _load_data()
    return data.get(str(chat_id), {}).get("linkedin_profile", "")


def set_user_profile(chat_id: int, profile: str) -> None:
    """Saves the user's personal profile text."""
    data = _load_data()
    key = str(chat_id)
    if key not in data:
        data[key] = {"topics": []}
    data[key]["linkedin_profile"] = profile.strip()
    _save_data(data)
