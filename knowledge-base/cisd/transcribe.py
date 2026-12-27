"""Resumable local ASR; completed segments are preserved across restarts."""
from pathlib import Path
import json, time, os, subprocess
import numpy as np
os.environ.setdefault('HF_HUB_DISABLE_XET','1')
from faster_whisper import WhisperModel
root=Path(__file__).resolve().parent
model=WhisperModel('small.en',device='cpu',compute_type='int8',cpu_threads=3,num_workers=1)
for name in ['confirmations','shortcut']:
    out=root/'transcripts';out.mkdir(exist_ok=True)
    target=out/f'{name}.segments.jsonl';metadata=out/f'{name}.metadata.json'
    if metadata.exists() and json.loads(metadata.read_text()).get('status')=='complete':
        print(name,'already complete',flush=True);continue
    rows=[]
    if target.exists():
        for line in target.read_text().splitlines():
            try: rows.append(json.loads(line))
            except json.JSONDecodeError: break
    offset=float(rows[-1]['end']) if rows else 0.0
    # Rewrite only the existing verified complete lines, dropping any interrupted tail.
    target.write_text(''.join(json.dumps(r)+'\n' for r in rows))
    (out/f'{name}.txt').write_text(''.join(f"[{r['start']:.2f}–{r['end']:.2f}] {r['text'].strip()}\n" for r in rows))
    started=time.time()
    print(name,'resume from',offset,flush=True)
    audio=subprocess.check_output(['ffmpeg','-v','error','-i',str(root/'source'/f'{name}.mp4'),'-f','f32le','-ac','1','-ar','16000','pipe:1'])
    samples=np.frombuffer(audio,dtype=np.float32)
    duration=len(samples)/16000
    segments,info=model.transcribe(samples[int(offset*16000):],language='en',beam_size=5,vad_filter=True,word_timestamps=True)
    meta={'source':name+'.mp4','model':'faster-whisper small.en int8','language':info.language,'duration':duration,'status':'processing','resumed_at':offset}
    metadata.write_text(json.dumps(meta,indent=2))
    with target.open('a') as j,(out/f'{name}.txt').open('a') as t:
        for seg in segments:
            row={'start':offset+seg.start,'end':offset+seg.end,'text':seg.text,'avg_logprob':seg.avg_logprob,'no_speech_prob':seg.no_speech_prob,'words':[{'start':offset+w.start,'end':offset+w.end,'word':w.word,'probability':w.probability} for w in seg.words or []]}
            rows.append(row);j.write(json.dumps(row)+'\n');j.flush()
            t.write(f"[{row['start']:.2f}–{row['end']:.2f}] {seg.text.strip()}\n");t.flush()
            print(name,round(row['end']),flush=True)
    (out/f'{name}.json').write_text(json.dumps(rows,indent=2))
    meta.update(status='complete',last_run_elapsed_seconds=time.time()-started,segments=len(rows))
    metadata.write_text(json.dumps(meta,indent=2))
