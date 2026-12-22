def gen_events(old_state, new_state, ts):
    """Сгенерировать события по изменившимся битам."""
    events = []
    for i in range(8):
        comp = i + 1
        old_run = (old_state >> (i * 2)) & 1
        new_run = (new_state >> (i * 2)) & 1
        old_load = (old_state >> (i * 2 + 1)) & 1
        new_load = (new_state >> (i * 2 + 1)) & 1
        if old_run != new_run:
            events.append((ts, comp, 'start' if new_run else 'stop'))
        if old_load != new_load:
            events.append((ts, comp, 'load' if new_load else 'unload'))
    return events


def bits_to_state(bits):
    return sum((1 << i) for i, b in enumerate(bits[:16]) if b)