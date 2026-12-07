def allowed(requests_in_window, limit=100):
    return requests_in_window < limit


def retry_after(requests_in_window, limit=100, window_s=60):
    if allowed(requests_in_window, limit):
        return 0
    over = requests_in_window - limit + 1
    return min(window_s, over * 2)


def bucket_for(user_id, buckets=8):
    return sum(ord(c) for c in user_id) % buckets
