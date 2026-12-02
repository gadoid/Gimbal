"""让测试能 import 仓内相邻的 gimbal_plate 与 gimbal_bootstrap 自身。

不 `pip install -e` —— 那会改用户环境。仓内相对路径足够，且契约验证本来
就该贴着这份 checkout 跑，而不是某个已安装的旧版本。两个路径都挂：
gimbal_plate 在 repo/src；gimbal_bootstrap 在本包的上一级（从仓库根跑
pytest 时，rootdir 不在本包目录，这条不挂就收集期 ImportError）。
"""

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_REPO = _HERE.parents[2]
for _p in (_REPO / "src", _HERE.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
