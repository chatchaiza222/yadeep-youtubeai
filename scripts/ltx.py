"""Use the installed Cinema 10.1 Full tools for generated acting and dialogue only."""
import os
from pathlib import Path
import subprocess
import sys

TOOLS={
    'board':('board81.py',),
    'plan':('ltx_batch.py','plan'),
    'send':('ltx_batch.py','send'),
    'resume':('ltx_batch.py','resume'),
    'recover':('ltx_batch.py','recover'),
    'voice':('voice.py','--provider','minimax','--ltx-native'),
    **{key:('phrase_dub.py',key) for key in ('scan','propose','render','verify')},
    'check':('ltx_dub.py',)
}

def main(args):
    if not args or args[0] in ('--help','-h'):
        print('Cinema 10.1 • LTX-2.5 Batch / MiniMax • '+', '.join(TOOLS))
        print('Use an action followed by --help. The Full skill is required.')
        return 0
    action,*extra=args
    if action not in TOOLS:
        raise SystemExit('Unknown LTX action. Use --help.')
    if action=='voice' and any(arg.split('=')[0] in ('--mode','--provider','--ltx-native','--preview') for arg in extra):
        raise SystemExit('LTX acting uses MiniMax native dialogue only.')
    if action=='check' and not any(x in ('-h','--help') or x.split('=')[0]=='--video' for x in extra):
        raise SystemExit('Supply --video with the verified dialogue master.')
    home=Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex')
    installed=home/'skills'/'yadeep-youtubeai-full'/'scripts'
    if not home.is_absolute() or not all((installed/f).is_file() for f in ('phrase_dub.py','ltx_batch.py','voice.py','ltx_dub.py')):
        raise SystemExit('Install yadeep-youtubeai-full Cinema 10.1 in the Codex skills folder.')
    name,*prefix=TOOLS[action]
    env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')
    for key in list(env):
        if key.upper().startswith('QAPI_') and action not in ('send','resume','recover'):
            env.pop(key)
        elif key.upper().startswith('VIBI_') and action!='voice':
            env.pop(key)
    env.pop('PYTHONPATH',None)
    env.pop('PYTHONHOME',None)
    return subprocess.call([sys.executable,'-B','-X','utf8',str(installed/name),*prefix,*extra],env=env)

if __name__=='__main__':
    raise SystemExit(main(sys.argv[1:]))
