def _login(client):
    client.post("/api/auth/login", json={"login": "walseg01", "password": "walseg01"})


def test_journal_seed_rows(client):
    _login(client)
    res = client.get("/api/journal/recent")
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) >= 1
    assert any(row["action"] == "seed_segment" for row in items)


def test_slotbook_discover(client):
    _login(client)
    res = client.get("/api/slotbook/faults")
    items = res.json()["items"]
    assert len(items) == 15
    by_slug = {item["slug"]: item for item in items}
    # walseg-08 / 切口 08 已真实接线（载荷中段零字节空洞闸 + 乙口径落账）。
    assert by_slug["payload_hole"]["wired"] is True
    assert by_slug["payload_hole"]["cut_id"] == 8
    assert by_slug["payload_hole"]["page_type"] == 0xA8
    # 其余十四个切口仍是空桩。
    assert all(item["wired"] is False for slug, item in by_slug.items() if slug != "payload_hole")
    slugs = set(by_slug)
    assert "torn_magic" in slugs
    assert "mix_read_quarantine" in slugs
