from collector import modbus


def test_gen_events_start_stop():
    evs = modbus.gen_events(0, 1, 100)          # бит0 = run компр.1
    assert evs == [(100, 1, 'start')]


def test_gen_events_load_unload():
    evs = modbus.gen_events(0, 1 << 8, 100)     # бит8 = load компр.1
    assert evs == [(100, 1, 'load')]


def test_gen_events_multiple_comps():
    old = 0
    new = 1 | (1 << 9)                          # run компр.1 + load компр.2
    evs = modbus.gen_events(old, new, 100)
    assert (100, 1, 'start') in evs
    assert (100, 2, 'load') in evs


def test_bits_to_state():
    bits = [1, 0, 1, 0] + [0] * 12
    assert modbus.bits_to_state(bits) == 5


def test_get_run_load():
    state = 1 | (1 << 8) | (1 << 1) | (1 << 9)
    # компр.1: run=1, load=1; компр.2: run=1, load=1
    assert modbus.get_run(state, 0) == 1
    assert modbus.get_load(state, 0) == 1
    assert modbus.get_run(state, 1) == 1
    assert modbus.get_load(state, 1) == 1
    assert modbus.get_run(state, 2) == 0
    assert modbus.get_load(state, 2) == 0