from __future__ import annotations
import os
import time
from collections import defaultdict
from fastapi import HTTPException

_DAILY_BUCKETS: dict[str, tuple[str, int]] = defaultdict(lambda: ("", 0))


def check_daily_quota(actor_key: str, action: str, env_var: str, default_limit: int, label_vi: str) -> None:
    """Giới hạn số lượt thao tác theo ngày cho mỗi người dùng/IP, trả lỗi tiếng Việt thân thiện."""
    limit = max(1, int(os.getenv(env_var, str(default_limit)) or str(default_limit)))
    today = time.strftime("%Y-%m-%d", time.gmtime())
    bucket_key = f"{action}:{actor_key}"
    cur_day, count = _DAILY_BUCKETS[bucket_key]
    if cur_day != today:
        cur_day, count = today, 0
    if count >= limit:
        raise HTTPException(
            status_code=429,
            detail=f"Bạn đã đạt giới hạn {limit} lượt {label_vi}/ngày. Vui lòng thử lại vào ngày mai.",
        )
    _DAILY_BUCKETS[bucket_key] = (cur_day, count + 1)
