def test_init_db_crea_tablas(conn):
    tablas = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"salons", "users", "clients", "services", "visits", "coupons", "messages"} <= tablas
