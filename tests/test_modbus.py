from collector import modbus


def test_gen_events_start_stop():
    evs = modbus.gen_events(0, 1, 100)
    assert evs == [(100, 1, 'start')]


def test_gen_events_load_unload():
    evs = modbus.gen_events(1, 3, 100)
    assert evs == [(100, 1, 'load')]


def test_gen_events_multiple_comps():
    # комп 1 включён (bit0), комп 2 загружен (bit3)
    old = 0
    new = 1 | (1 << 3)
    evs = modbus.gen_events(old, new, 100)
    assert (100, 1, 'start') in evs
    assert (100, 2, 'load') in evs


def test_bits_to_state():
    bits = [1, 0, 1, 0] + [0] * 12
    assert modbus.bits_to_state(bits) == 5