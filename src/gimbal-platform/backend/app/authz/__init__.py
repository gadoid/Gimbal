"""授权体系包(授权体系实现方案 §4.1):登记一次、处处求值。

切片 1a 落地的是求值器与表 C:主体(:mod:`.subjects`)、求值上下文
(:mod:`.context`)、表 C 登记与三态求值(:mod:`.behaviors`)。全部是纯
函数,不改任何闸 —— 闸收编从切片 1b 起,逐族改读这里。

包级只导出业务代码该用的名字。三态 ``Bound``、``bound()``、``hit()``
留在 :mod:`.behaviors`,只供本包内的门与生成函数使用。
"""
from __future__ import annotations

from .behaviors import TABLE_C, project_behaviors
from .context import AuthzContext
from .subjects import Subject, subject_of

__all__ = ["TABLE_C", "AuthzContext", "Subject", "project_behaviors", "subject_of"]
