"""generate_tokens.py — proof.tokens.css 生成器(前端落地版)。

权威来源是同目录的 proof.tokens.json(设计包 Proof_Design_V1.1 的原样
拷贝);本脚本派生 proof.tokens.css,组件只通过 --proof-* 引用语义变量。
改色序:先改 JSON → `python3 generate_tokens.py` → 色表/预览同步。禁止
在别处手写第二套色值(legacy token 族一律是 --proof-* 的别名)。

与设计包原版生成器的差别(原版只产出 primitive / semantic / component
三段,这里按同一份 JSON 多派生三组,仍无手写值):
  1. 品牌色阶 --proof-brand-<hue>-<step>:按规范 §4.1 公式(100/300 与白
     按 sRGB 通道混合 80%/40%,500 = 原色,700/900 与黑混合 25%/50%)由
     primitive 计算,结果与文档色表逐位一致;仅用于装饰 / 品牌展示,
     不能替代语义色;
  2. 稳定名 --proof-dark-<token> / --proof-light-<token>:深 / 浅两套语义值
     各自挂在 :root 的固定名下(与 [data-theme="dark"] 块同值),与当前主题
     无关。用途:常暗 chrome(侧栏 / 顶栏两套主题都是深底)要"深底上的浅字"
     → dark-*;实色状态底上的硬编码白字(按钮 / 方法徽标 / 计数气泡)在深色
     主题下仍需深底 → light-*;
  3. RGB 通道 --proof-rgb-<token>(随主题)/ --proof-dark-rgb-<token> /
     --proof-light-rgb-<token>(稳定名):"r g b" 三元组,供 tailwind.config 的
     rgb(var(--…) / <alpha-value>) 透明度修饰。
"""
import json
from pathlib import Path

p = Path(__file__).resolve().parent
x = json.loads((p / 'proof.tokens.json').read_text())


def kebab(k):
    return k.replace('_', '-')


def vars(d, prefix=''):
    return '\n'.join(f'  --proof-{prefix}{kebab(k)}: {v};' for k, v in d.items())


def hex_rgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb_vars(d, prefix=''):
    return '\n'.join(
        f'  --proof-{prefix}rgb-{kebab(k)}: {r} {g} {b};'
        for k, h in d.items() for (r, g, b) in (hex_rgb(h),))


# ── 品牌色阶(§4.1):step → (混合比例, 是否与白混合) ──────────────────
SCALE = {'100': (0.8, True), '300': (0.4, True), '500': (0, False),
         '700': (0.25, False), '900': (0.5, False)}


def scale(h):
    out = {}
    for step, (w, white) in SCALE.items():
        r, g, b = hex_rgb(h)
        mix = lambda v: round(v * (1 - w) + 255 * w) if white else round(v * (1 - w))
        out[step] = '#%02X%02X%02X' % (mix(r), mix(g), mix(b))
    return out


light, dark = x['semantic']['light'], x['semantic']['dark']
scale_vars = '\n'.join(
    f'  --proof-brand-{hue}-{step}: {v};'
    for hue, h in x['primitive'].items() for step, v in scale(h).items())
scale_rgb = '\n'.join(
    f'  --proof-brand-rgb-{hue}-{step}: {r} {g} {b};'
    for hue, h in x['primitive'].items()
    for step, hx in scale(h).items() for (r, g, b) in (hex_rgb(hx),))

css = (
    '/* Generated from proof.tokens.json; do not edit directly. */\n'
    '/* ── Primitive:品牌原色 ─────────────────────────────────────── */\n'
    ':root {\n' + vars(x['primitive'], 'brand-') + '\n'
    '  /* 品牌色阶(规范 §4.1;装饰 / 品牌展示专用,不替代语义色)*/\n' + scale_vars + '\n'
    '  /* 品牌色阶 RGB 通道 */\n' + scale_rgb + '\n'
    '  /* ── Semantic · 浅色(缺省)──────────────────────────────── */\n' + vars(light) + '\n'
    '  /* ── Semantic · 稳定名:深色(反白 / 常暗 chrome)与浅色(实色状态底)── */\n'
    + vars(dark, 'dark-') + '\n' + vars(light, 'light-') + '\n'
    '  /* ── Component:组件引用层 ────────────────────────────────── */\n'
    + vars({k: f'var(--proof-{kebab(v)})' for k, v in x['component'].items()}, 'component-') + '\n'
    '  /* ── RGB 通道(Tailwind <alpha-value> 修饰):随主题 / 深色稳定名 ── */\n'
    + rgb_vars(light, '') + '\n' + rgb_vars(dark, 'dark-') + '\n' + rgb_vars(light, 'light-') + '\n'
    '}\n'
    '/* ── Semantic · 深色(useTheme 写 html[data-theme=dark]):只覆盖随主题的\n'
    '   --proof-* 与 --proof-rgb-*;深色稳定名与色阶不随主题,留在 :root ── */\n'
    '[data-theme="dark"] {\n' + vars(dark) + '\n' + rgb_vars(dark) + '\n}\n'
)

(p / 'proof.tokens.css').write_text(css)
print('wrote', p / 'proof.tokens.css', len(css.splitlines()), 'lines')
