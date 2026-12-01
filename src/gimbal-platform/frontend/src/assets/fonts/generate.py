#!/usr/bin/env python3
"""generate.py — 自托管字体文件同步 + 中文分片 @font-face 表生成。

来源 = fontsource 官方 npm 包(三款字体均为 SIL OFL 1.1,可随应用分发;
许可文本随各字体目录一起落地,改字体版本时一并更新):
  @fontsource-variable/inter 5.3.0           英文 UI(规范 §5:Inter)
  @fontsource-variable/jetbrains-mono 5.3.0  代码 / 日志(规范 §5:JetBrains Mono)
  @fontsource-variable/noto-sans-sc 5.3.1    中文(规范 §5:思源黑体 / Noto Sans SC)

用法:先在隔离目录取包并解包(npm pack <pkg>@<ver> → tar -xzf,得到 package/),
再执行
  python3 -I src/assets/fonts/generate.py <解包根目录>
<解包根目录> 下需有 inter/ jetbrains-mono/ noto-sans-sc/ 三个目录(各为一个
package/ 的内容)。

产物:
  src/assets/fonts/<family>/*.woff2 + LICENSE
  src/styles/fonts-cjk.css —— 101 个 unicode-range 分片,浏览器只拉页面用到
    的片;族名写作 'Noto Sans SC' 对齐规范;URL 走相对路径交给 Vite 内容
    哈希 —— nginx 对 woff2 一律 immutable 长缓存,不带哈希的文件名改版后
    客户端会卡在旧文件。
Inter / JetBrains Mono 只取拉丁 wght 变量字体各一个文件(全字重),它们的
@font-face 手写在 src/styles/fonts.css(两段,不生成了)。
"""
import re
import shutil
import sys
from pathlib import Path

FONTS = Path(__file__).resolve().parent            # src/assets/fonts
STYLES = FONTS.parent.parent / 'styles'            # src/styles
LATIN = {
    'inter': 'inter-latin-wght-normal.woff2',
    'jetbrains-mono': 'jetbrains-mono-latin-wght-normal.woff2',
}
CJK = 'noto-sans-sc'
HEADER = """/* Generated from @fontsource-variable/noto-sans-sc 5.3.1 by
   src/assets/fonts/generate.py; do not edit directly.

   中文 UI 字体(Proof Design V1.1 §5:思源黑体 / Noto Sans SC,SIL OFL 1.1,
   许可文本在 src/assets/fonts/noto-sans-sc/LICENSE)。按 unicode-range 切成
   101 片,浏览器只拉页面用到的片;族名对齐规范写作 'Noto Sans SC'。 */
"""


def sync_latin(src: Path) -> None:
    for family, name in LATIN.items():
        out = FONTS / family
        out.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / family / 'files' / name, out / name)
        shutil.copyfile(src / family / 'LICENSE', out / 'LICENSE')


def sync_cjk(src: Path) -> None:
    out = FONTS / CJK
    out.mkdir(parents=True, exist_ok=True)
    files = sorted((src / CJK / 'files').glob('*.woff2'))
    if not files:
        sys.exit('no woff2 under ' + str(src / CJK / 'files'))
    for f in files:
        shutil.copyfile(f, out / f.name)
    shutil.copyfile(src / CJK / 'LICENSE', out / 'LICENSE')

    css = (src / CJK / 'index.css').read_text(encoding='utf-8')
    css, n_family = re.subn(r"font-family: 'Noto Sans SC Variable'", "font-family: 'Noto Sans SC'", css)
    css, n_url = re.subn(r"url\(\./files/([^)]+)\)", r"url('../assets/fonts/noto-sans-sc/\1')", css)
    if n_family != len(files) or n_url != len(files):
        sys.exit(f'unexpected index.css shape: faces={n_family} urls={n_url} files={len(files)}')
    (STYLES / 'fonts-cjk.css').write_text(HEADER + css, encoding='utf-8')
    print(f'{CJK}: {len(files)} slices, fonts-cjk.css written')


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    src = Path(sys.argv[1]).resolve()
    sync_latin(src)
    sync_cjk(src)
    print('fonts synced')


if __name__ == '__main__':
    main()
