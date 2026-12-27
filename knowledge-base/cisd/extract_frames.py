"""Extract lossless native-resolution PNGs at exact 10-second source offsets."""
from pathlib import Path
import subprocess,json,hashlib
root=Path(__file__).resolve().parent
for name in ['shortcut','confirmations']:
    source=root/'source'/f'{name}.mp4';dest=root/'frames'/name;dest.mkdir(parents=True,exist_ok=True)
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(source)]))
    stream=next(x for x in probe['streams'] if x['codec_type']=='video')
    subprocess.run(['ffmpeg','-y','-hide_banner','-loglevel','error','-i',str(source),'-vf','select=not(mod(n\\,300))','-fps_mode','vfr','-compression_level','6',str(dest/'%06d.png')],check=True)
    frames=[{'file':str(p.relative_to(root)),'seconds':(int(p.stem)-1)*10} for p in sorted(dest.glob('*.png'))]
    data={'source':str(source.relative_to(root)),'sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'width':stream['width'],'height':stream['height'],'fps':stream['r_frame_rate'],'duration':float(probe['format']['duration']),'extraction':'select every 300th original frame at 30fps; PNG native resolution; no upscale','frames':frames}
    (root/f'{name}.manifest.json').write_text(json.dumps(data,indent=2))
