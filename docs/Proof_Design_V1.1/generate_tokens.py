import json
from pathlib import Path
p=Path(__file__).resolve().parent
x=json.loads((p/'proof.tokens.json').read_text())
def vars(d,prefix=''):
 return '\n'.join(f'  --proof-{prefix}{k.replace("_","-")}: {v};' for k,v in d.items())
css='/* Generated from proof.tokens.json; do not edit directly. */\n:root {\n'+vars(x['primitive'],'brand-')+'\n'+vars(x['semantic']['light'])+'\n'+vars({k:f'var(--proof-{v.replace("_","-")})' for k,v in x['component'].items()},'component-')+'\n}\n[data-theme="dark"] {\n'+vars(x['semantic']['dark'])+'\n}\n'
(p/'proof.tokens.css').write_text(css)
