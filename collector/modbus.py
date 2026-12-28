def get_run(state, i):
    """i: 0..7. Работа — биты 0..7."""
    return (state >> i) & 1


def get_load(state, i):
    """i: 0..7. Загрузка — биты 8..15."""
    return (state >> (8 + i)) & 1


def gen_events(old_state, new_state, ts):
    """Сгенерировать события по изменившимся битам."""
    events = []
    for i in range(8):
        comp = i + 1
        old_run = get_run(old_state, i)
        new_run = get_run(new_state, i)
        old_load = get_load(old_state, i)
        new_load = get_load(new_state, i)
        if old_run != new_run:
            events.append((ts, comp, 'start' if new_run else 'stop'))
        if old_load != new_load:
            events.append((ts, comp, 'load' if new_load else 'unload'))
    return events


def bits_to_state(bits):
    return sum((1 << i) for i, b in enumerate(bits[:16]) if b)