"""Check the extracted work tree and run the tests in an isolated copy."""
from pathlib import Path
import hashlib
import shutil
import subprocess as sp
import sys
import tempfile


def main():
    here=Path(__file__).resolve().parent
    skill=here/'cuelane'
    expected=dict(line.split('  ',1)[::-1] for line in (skill/'SHA256SUMS.txt').read_text('utf8').splitlines())
    actual={p.relative_to(skill).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in skill.rglob('*') if p.is_file() and p.name != 'SHA256SUMS.txt' and '__pycache__' not in p.parts}
    if expected != actual:
        raise SystemExit('Skill integrity check failed.')
    with tempfile.TemporaryDirectory(prefix='lane-check-') as temp:
        for path in [*sorted((skill/'scripts').glob('*.py')),*sorted((here/'tests').glob('test*.py'))]:
            shutil.copyfile(path,Path(temp,path.name))
        if not Path(temp,'test_cuelane_oracle.py').is_file() or not Path(temp,'test_slide_oracle.py').is_file() or not Path(temp,'test_ass.py').is_file():
            raise SystemExit('Tests missing.')
        p=sp.run([sys.executable,'-I','-B','-m','unittest','discover','-s',temp,'-p','test*.py','-v'],cwd=temp)
        return p.returncode


if __name__=='__main__':
    sys.exit(main())
