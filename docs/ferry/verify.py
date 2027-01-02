"""Re-run the release examples and verify the ferry ASS exports. Python 3.12, FFmpeg, ffprobe."""
from pathlib import Path
from fractions import Fraction
from tempfile import TemporaryDirectory
import hashlib, json, os, shutil, subprocess, sys

here = Path(__file__).resolve().parent
root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else here.parents[1]
os.chdir(here)
examples = root / 'cuelane/references/examples'
ff = shutil.which('ffmpeg')
if not ff or not (root / 'check.py').exists():
    raise SystemExit('Supply the path to the extracted CueLane v0.1.0 repository and install FFmpeg.')

def run(script, *args, code=0):
    p = subprocess.run([sys.executable, '-I', '-B', str(root / 'cuelane/scripts' / script), *args],
                       stdout=subprocess.PIPE, text=True)
    if p.returncode != code:
        raise RuntimeError(p.stdout)
    return json.loads(p.stdout)

def digest(file):
    return hashlib.sha256(Path(file).read_bytes()).hexdigest()

def require(ok, what):
    if not ok:
        raise RuntimeError(what)

def video(name, count):
    cmd = ['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0',
           '-show_entries', 'stream=codec_name,width,height,avg_frame_rate,nb_read_frames,duration',
           '-of', 'json', name]
    v = json.loads(subprocess.check_output(cmd))['streams'][0]
    require((v['width'], v['height'], v['avg_frame_rate'], int(v['nb_read_frames']), float(v['duration']))
            == (1280, 720, '24/1', count, count/24), name)
    subprocess.run([ff, '-v', 'error', '-xerror', '-i', name, '-f', 'null', '-'], check=True)
    return v

def measure(name, placements):
    cmd = [ff, '-loglevel', 'error', '-f', 'lavfi', '-i',
           'color=c=black@0:s=640x360:r=24:d=4,format=rgba', '-vf',
           f'ass={name}.ass:alpha=1,alphaextract', '-pix_fmt', 'gray', '-f', 'rawvideo', '-']
    raw = subprocess.check_output(cmd)
    require(len(raw)==96*640*360, 'Expected 96 alpha masks')
    hits = []
    for n in range(96):
        a = raw[n*640*360:(n+1)*640*360]
        px,py,w,h = placements[n//48]['glyphs']
        rows = [a[y*640:y*640+640] for y in range(360)]
        active = [y for y,r in enumerate(rows) if r.strip(b'\0')]
        left = min(640-len(rows[y].lstrip(b'\0')) for y in active)
        right = max(len(rows[y].rstrip(b'\0')) for y in active)
        require([left,min(active),right-left,max(active)-min(active)+1]==[px,py,w,h],
                f'Font or renderer mismatch at frame {n}')
        # Count nonzero pixels whose centers are inside the supplied ferry box.
        x = 12+42*Fraction(n,24) if n < 48 else 96+74*Fraction(n-48,24)
        start = -(-(x-Fraction(1,2))//1)
        if any(r[start:start+56].strip(b'\0') for r in rows[260:316]):
            hits.append(n)
    return dict(frames_checked=96, frames_with_subtitle_alpha_inside_track=len(hits),
                first_frame=hits[0] if hits else None, last_frame=hits[-1] if hits else None)

report = {'python':sys.version.split()[0], 'ffmpeg':subprocess.check_output([ff,'-version'],text=True).split()[2]}
for limit in (92,93,150):
    result = run('cuelane.py', examples/'geometry.json', '--slide','bottom','--limit',str(limit),
                 code=2 if limit==92 else 0)
    expect = {'ok':False,'code':'NO_COMMON_SHIFT'} if limit==92 else {'ok':True,'dx':93,'allowed':[[93,limit]]}
    require(result==expect,'Unexpected geometry result')
    report['limit_'+str(limit)]=result
with TemporaryDirectory() as temp:
    for name in ('original','before','after'):
        config, srt = (examples/'captions.json', examples/'sample.srt') if name=='original' else (name+'.json','ferry.srt')
        args = ('cuelane_ass.py', config, srt, '--ffmpeg',ff,'--explain')
        dry = run(*args)
        target = Path(temp)/(name+'.ass')
        out = run(*args,'--out',target)
        require(out['saved'] and out['sha256']==digest(target)==dry['sha256'],name+' export mismatch')
        report[name] = dict(dx=out['slide']['dx'], fonts=out['fonts_used'],sha256=out['sha256'],
                            warnings=out['warnings'],switches=out['switches'])
        if name=='original':
            continue
        require(out['sha256']==digest(name+'.ass'), 'ASS differs from reference. Check font and renderer.')
        require(not out['warnings'] and out['switches']==0 and out['slide']['dx']==(93 if name=='after' else 0), name)
        report[name].update(measure(name,out['placements']))
require(report['after']['frames_with_subtitle_alpha_inside_track']==0 and
        report['before']['frames_with_subtitle_alpha_inside_track']>0,'Unexpected overlap result')
report['demo'] = video('CueLane-Demo.mp4',504)
report['clean'] = video('ferry-clean.mp4',96)
print(json.dumps(report,indent=2))
