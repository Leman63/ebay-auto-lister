from worker.workflows.publish_item import price_range


def test_price_range_empty() -> None:
    assert price_range([]) == (None, None)


def test_price_range_single_price() -> None:
    assert price_range([42.0]) == (42.0, 42.0)


def test_price_range_uses_percentiles() -> None:
    prices = [float(p) for p in range(10, 110, 10)]  # 10..100
    low, high = price_range(prices)
    assert low == 10.0
    assert high == 100.0


def test_price_range_mixed_order() -> None:
    low, high = price_range([99.9, 10.0, 50.0, 20.0])
    assert low == 10.0
    assert high == 99.9
