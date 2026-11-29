"""争用矩阵：同板双源喂狗，钉死并喂臂。

同一「先拍未收口再打后拍」夹具下：硬锁臂后拍必须失败、并喂臂后拍必须延占成功，
两臂结论相反。本仓钉死并喂臂，以下测试压并喂臂结论，并同时压住硬锁臂的
标志性行为（整笔拒、无延占字段）不得出现。矩阵全表见 docs/feed-mutex.md。
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.feedlock import FEED_MUTEX_ARM
from tests.conftest import board_row


def test_夹具_先拍未收口再打后拍_并喂臂延占成功(client, board):
    """夹具：先留一笔未收口喂狗，再打后拍。并喂臂：后拍必须延占成功（硬锁臂则必须失败）。"""
    bid = board["id"]
    r1 = client.post("/api/节拍/喂狗", json={"board_id": bid, "source": "人工"})
    assert r1.status_code == 200 and r1.json()["结果"] == "开喂"
    gen = r1.json()["世代"]

    r2 = client.post("/api/节拍/喂狗", json={"board_id": bid, "source": "旁路", "extend_sec": 6})
    assert r2.status_code == 200, "并喂臂：后拍不得被硬锁整笔拒掉"
    body = r2.json()
    assert body["口径"] == "并喂"
    assert body["结果"] == "并喂"
    assert body["世代"] == gen, "后拍并入先拍同代，不得另起世代"
    assert body["延占秒"] == 6

    # 两路流水对照：拍流水两笔同代（开喂+并喂），占用流水只有一笔
    ticks = client.get(f"/api/节拍?board_id={bid}").json()
    assert len(ticks) == 2
    assert {t["generation"] for t in ticks} == {gen}
    assert {t["kind"] for t in ticks} == {"开喂", "并喂"}
    assert {t["source"] for t in ticks} == {"人工", "旁路"}
    holds = client.get(f"/api/占用?board_id={bid}").json()
    assert len(holds) == 1
    assert holds[0]["merge_count"] == 1 and holds[0]["extended_sec"] == 6
    assert holds[0]["自洽"] is True

    # 板卡册世代列只进一格，不得装成两拍各自涨代
    assert board_row(client, bid)["feed_generation"] == gen + 1

    # 双拍投影：同代延占，不计双成
    proj = client.get(f"/api/对读/板/{bid}").json()["双拍投影"]
    assert proj["自洽"] is True
    assert "并喂延占同代" in proj["口径结论"]
    assert len(proj["拍流水"]) == 2

    # 事件旁读协同：开喂、并喂延占各一笔，延占秒数可旁读
    events = client.get("/api/事件?limit=100").json()
    mine = [e for e in events if f"板#{bid} " in e["detail"]]
    assert any(e["kind"] == "开喂" for e in mine)
    assert any(e["kind"] == "并喂延占" and "延占6s" in e["detail"] for e in mine)


def test_收口后再喂_另起世代(client, board):
    bid = board["id"]
    g1 = client.post("/api/节拍/喂狗", json={"board_id": bid}).json()["世代"]
    r = client.post("/api/节拍/收口", json={"board_id": bid, "outcome": "成"})
    assert r.status_code == 200 and r.json()["结果"] == "已收口"
    r = client.post("/api/节拍/喂狗", json={"board_id": bid, "source": "旁路"})
    assert r.json()["结果"] == "开喂" and r.json()["世代"] == g1 + 1
    assert board_row(client, bid)["feed_generation"] == g1 + 2


def test_两人同点_世代只进一格(client, board):
    """双人同点（双源混排）：并发喂狗，结局必须是一拍开喂、其余并喂，世代只进一格。"""
    bid = board["id"]
    n = 6

    def hit(i):
        c = TestClient(app)
        src = "人工" if i % 2 == 0 else "旁路"
        return c.post("/api/节拍/喂狗", json={"board_id": bid, "source": src})

    with ThreadPoolExecutor(max_workers=n) as ex:
        rs = list(ex.map(hit, range(n)))

    assert all(r.status_code == 200 for r in rs), [r.text for r in rs]
    results = [r.json()["结果"] for r in rs]
    assert results.count("开喂") == 1, "同一时刻只许一拍开喂"
    assert results.count("并喂") == n - 1

    b = board_row(client, bid)
    assert b["feed_generation"] == 2, "世代只前进一格"
    holds = client.get(f"/api/占用?board_id={bid}").json()
    assert len(holds) == 1
    h = holds[0]
    assert h["merge_count"] == n - 1
    assert h["extended_sec"] == (n - 1) * 8, "默认延占=板超时8s，逐笔可核"
    assert h["自洽"] is True
    ticks = client.get(f"/api/节拍?board_id={bid}").json()
    assert len(ticks) == n and {t["generation"] for t in ticks} == {1}


def test_半截并喂不留脏代(client, board):
    """半截并喂：延占越顶在事务中段爆掉，必须整笔回滚——不留拍、不涨代、先拍原样。"""
    bid = board["id"]
    assert client.post("/api/节拍/喂狗", json={"board_id": bid, "source": "人工"}).json()["结果"] == "开喂"
    for _ in range(2):
        r = client.post("/api/节拍/喂狗", json={"board_id": bid, "source": "旁路", "extend_sec": 300})
        assert r.status_code == 200 and r.json()["结果"] == "并喂"

    # 第三笔：累计 900s 越过 600s 硬顶，在拍已入账、延占落库时炸 CHECK → 整笔回滚
    r = client.post("/api/节拍/喂狗", json={"board_id": bid, "source": "旁路", "extend_sec": 300})
    assert r.status_code == 409
    detail = r.json()["detail"]
    assert detail["错误"] == "延占越顶，半截并喂已整笔回滚"
    assert detail["已延占"] == 600 and detail["欲延占"] == 300

    # 先拍原样：占用还是 600s/2 次并喂，拍流水没有第三笔并喂
    h = client.get(f"/api/占用?board_id={bid}").json()[0]
    assert h["extended_sec"] == 600 and h["merge_count"] == 2 and h["有效状态"] == "未收口"
    ticks = client.get(f"/api/节拍?board_id={bid}").json()
    assert len(ticks) == 3 and [t["kind"] for t in ticks].count("并喂") == 2
    # 世代没脏：板卡册世代列仍是开喂后的值
    assert board_row(client, bid)["feed_generation"] == 2
    # 事件旁读没有第三笔并喂延占
    events = client.get("/api/事件?limit=200").json()
    assert len([e for e in events if e["kind"] == "并喂延占" and f"板#{bid} " in e["detail"]]) == 2
    # 双拍投影自洽，不算半截账
    proj = client.get(f"/api/对读/板/{bid}").json()["双拍投影"]
    assert proj["自洽"] is True


def test_先拍失败回滚后后拍立刻可喂(client, board):
    bid = board["id"]
    gen = client.post("/api/节拍/喂狗", json={"board_id": bid, "source": "人工"}).json()["世代"]
    assert board_row(client, bid)["feed_generation"] == gen + 1

    r = client.post("/api/节拍/收口", json={"board_id": bid, "outcome": "败", "reason": "狗未认领"})
    assert r.status_code == 200 and r.json()["结果"] == "已回滚"
    # 失败回到开喂前的世代快照
    assert board_row(client, bid)["feed_generation"] == gen

    # 后拍立刻可喂，重占被还原的世代
    r = client.post("/api/节拍/喂狗", json={"board_id": bid, "source": "旁路"})
    assert r.status_code == 200
    assert r.json()["结果"] == "开喂" and r.json()["世代"] == gen

    # 读侧口径：已回滚的拍留在流水里备查，但投影不占世代
    holds = client.get(f"/api/占用?board_id={bid}").json()
    assert any(h["status"] == "已回滚" for h in holds)
    detail = client.get(f"/api/对读/板/{bid}").json()
    assert detail["当前占用"]["generation"] == gen
    assert detail["当前占用"]["有效状态"] == "未收口"


def test_延占到期投影收回(client):
    """延占到期：读侧重放投影收回，再喂开新拍；写路径把到期占用落库并旁读事件。"""
    b = client.post("/api/板卡", json={"name": "短租板", "timeout_sec": 2, "note": ""}).json()
    bid = b["id"]
    r = client.post("/api/节拍/喂狗", json={"board_id": bid, "source": "人工"})
    assert r.status_code == 200 and r.json()["结果"] == "开喂"
    r = client.post("/api/节拍/喂狗", json={"board_id": bid, "source": "旁路", "extend_sec": 2})
    assert r.status_code == 200 and r.json()["结果"] == "并喂"

    proj = next(p for p in client.get("/api/对读").json()["占用投影"] if p["板"] == bid)
    assert proj["状态"] == "未收口" and proj["再喂去向"] == "并入同代"

    time.sleep(4.3)  # 租约 2s + 延占 2s，越期
    proj = next(p for p in client.get("/api/对读").json()["占用投影"] if p["板"] == bid)
    assert proj["状态"] == "已到期收回", "延占到期，投影必须收回"
    assert proj["再喂去向"] == "开新拍"

    r = client.post("/api/节拍/喂狗", json={"board_id": bid, "source": "人工"})
    assert r.json()["结果"] == "开喂" and r.json()["世代"] == 2
    holds = client.get(f"/api/占用?board_id={bid}").json()
    expired = [h for h in holds if h["status"] == "已到期"]
    assert len(expired) == 1 and expired[0]["settle_kind"] == "到期收回"
    events = client.get("/api/事件?limit=200").json()
    assert any(e["kind"] == "占用收回" and f"板#{bid} " in e["detail"] for e in events)


def test_并喂中途改超时不脏代(client, board):
    """并喂中途改超时：在册占用按开喂快照走，改超时不回写历史 → 不脏代。"""
    bid = board["id"]
    client.post("/api/节拍/喂狗", json={"board_id": bid, "source": "人工"})  # 基础租约 8s
    client.post("/api/节拍/喂狗", json={"board_id": bid, "source": "旁路", "extend_sec": 5})
    r = client.post(f"/api/板卡/{bid}/改超时", json={"timeout_sec": 30})
    assert r.status_code == 200
    client.post("/api/节拍/喂狗", json={"board_id": bid, "source": "人工", "extend_sec": 7})
    r = client.post("/api/节拍/喂狗", json={"board_id": bid, "source": "旁路"})
    assert r.json()["结果"] == "并喂" and r.json()["延占秒"] == 30, "默认延占跟新超时走"

    h = client.get(f"/api/占用?board_id={bid}").json()[0]
    assert h["base_lease_sec"] == 8, "在册占用的基础租约是开喂快照，不被改超时回写"
    assert h["extended_sec"] == 5 + 7 + 30
    opened = datetime.fromisoformat(h["opened_at"])
    lease = datetime.fromisoformat(h["lease_until"])
    assert lease == opened + timedelta(seconds=8 + 42), "占用至=开拍+基础+累计延占，逐秒可核"
    assert h["自洽"] is True
    # 全程没涨代 → 不脏代
    assert board_row(client, bid)["feed_generation"] == 2
    proj = client.get(f"/api/对读/板/{bid}").json()["双拍投影"]
    assert proj["自洽"] is True


def test_硬锁并喂不混站(client, board):
    """臂在代码里钉死：板规里塞切换键无效，开喂前没有臂选择菜单。"""
    assert FEED_MUTEX_ARM == "并喂"
    assert client.get("/api/健康").json()["互斥臂"] == "并喂"
    r = client.post("/api/板规", json={"key": "feed_mutex_arm", "value": "硬锁"})
    assert r.status_code == 200  # 键能写进板规，但代码不读它

    bid = board["id"]
    client.post("/api/节拍/喂狗", json={"board_id": bid, "source": "人工"})
    r = client.post("/api/节拍/喂狗", json={"board_id": bid, "source": "旁路"})
    assert r.status_code == 200 and r.json()["结果"] == "并喂", "任何开关都不得把行为切到硬锁臂"


def test_开喂不接受延占秒数(client, board):
    """并喂字段与延占秒数自洽：无活令牌时 extend_sec 无处入账，整笔拒。"""
    r = client.post("/api/节拍/喂狗", json={"board_id": board["id"], "extend_sec": 5})
    assert r.status_code == 409
    assert r.json()["detail"]["错误"] == "开喂不接受延占秒数"
    assert client.get(f"/api/节拍?board_id={board['id']}").json() == []


def test_无占用收口硬拒(client, board):
    r = client.post("/api/节拍/收口", json={"board_id": board["id"], "outcome": "成"})
    assert r.status_code == 409
    assert r.json()["detail"]["错误"] == "无未收口占用"


def test_扳闩收回占用_恢复后另起世代(client, board):
    """闩协同：扳闩收回活令牌；扳闩中拒喂；恢复涨代后再喂开新拍。"""
    bid = board["id"]
    client.post("/api/节拍/喂狗", json={"board_id": bid})
    client.post("/api/闩/扳闩", json={"board_id": bid, "reason": "超时未喂"})
    h = client.get(f"/api/占用?board_id={bid}").json()[0]
    assert h["status"] == "已到期" and h["settle_kind"] == "扳闩收回"

    r = client.post("/api/节拍/喂狗", json={"board_id": bid})
    assert r.status_code == 409, "已扳闩须先恢复再喂"

    client.post("/api/闩/恢复", json={"board_id": bid, "reason": "人工恢复"})
    r = client.post("/api/节拍/喂狗", json={"board_id": bid})
    assert r.json()["结果"] == "开喂" and r.json()["世代"] == 3  # 1→开喂→2，恢复→3
