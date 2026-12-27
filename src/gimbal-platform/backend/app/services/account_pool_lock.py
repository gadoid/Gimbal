"""账户池取用面的事务级互斥(2026-12-26 第四轮评审 P1-01)。

身份条目取到哪一行,由「某个账户池里、某个系统下」的账户集合决定
(run_prepare._resolve_identities:同标签唯一 → 池内同名唯一 → 歧义 / 缺)。
批量换绑在提交前按这个集合逐条重演取用结果;行锁只锁得住身份条目,锁不住
「往集合里插新候选」—— 另一个事务在重演之后、提交之前新增一个同标签的同名
账户,换绑照常提交,实际执行取到的却不是用户选的那一行。

把「账户池 × 系统」当作一个**取用面**:换绑的重演取它的独占锁,会改变这个面上
候选集的账户写入(新建 / 删除 / 改所属系统)取它的共享锁 —— 都是 PostgreSQL
事务级咨询锁(pg_advisory_xact_lock[_shared]),提交或回滚才释放。效果:
换绑重演看到的集合到它提交为止不会再变(在途的写入已握着共享锁,换绑等它
落定;之后来的写入等换绑提交);写入与写入之间互不等待(同池同系统的两个
新建不必排队,冲突由唯一约束裁)。提交之后池再变,是换绑管不到的那一段
(换绑弹窗头部有全局说明)。

池坐标与 run_prepare._pool_clause 同一对参数 ``(请求人 id, 项目 id)``:
个人池 = ``(属主, None)``,项目池 = ``(None, 项目 id)``。一个事务要几个面时
按键排序后依次取,两笔写入不会交叉等待;锁键经 hashtextextended 压成
bigint,碰撞只会让不相干的两个面互相等待,不影响正确性。

没纳入的:用户 / 项目删除时对账户池的整池清理(那时池本身在消失;与换绑并发
的后果是条目指向一个已经不在的用户名 —— 下次预检按「缺账户」报出来,不会
静默取到别人);切换默认位不改指定用户名引用的候选集,不上锁。
"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

#: 取用面 = ((请求人 id, 项目 id), 系统)
ResolutionFace = tuple[tuple[int | None, int | None], str]

_SEED = 20261226


def _lock_key(face: ResolutionFace) -> str:
    (owner, project), system = face
    pool = f"u{owner}" if owner is not None else f"p{project}"
    return f"{pool}|{system}"


async def lock_resolution_pools(
    db: AsyncSession, *faces: ResolutionFace, shared: bool = False,
) -> None:
    """取「账户池 × 系统」取用面的事务级锁,握到本事务提交 / 回滚为止。

    ``shared=False``(独占)给批量换绑的重演;``shared=True``(共享)给账户
    的新建 / 删除 / 改所属系统。调用点须在改动账户行**之前**:锁语句也是一次
    查询,会触发 autoflush。只在 PostgreSQL 上成立(咨询锁);测试库与运行库
    同为 PostgreSQL。"""
    keys = sorted({_lock_key(face) for face in faces})
    sql = ("SELECT pg_advisory_xact_lock_shared(hashtextextended(:k, :seed))"
           if shared else
           "SELECT pg_advisory_xact_lock(hashtextextended(:k, :seed))")
    for key in keys:
        await db.execute(text(sql), {"k": key, "seed": _SEED})
