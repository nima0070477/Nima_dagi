"""Factball vertical edit. Local inputs only. Python 3 + FFmpeg."""
import json, math, subprocess, sys
from pathlib import Path

def run(*args):
    subprocess.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-n",*args],check=True)

def probe(p):
    return json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(p)]))

def local(name):
    p=Path(name).resolve(strict=True)
    if not p.is_file(): raise ValueError("Local files only")
    return str(p)

def edit(plan,out):
    inputs, filters, tracks = [], [], []
    total=0
    for i,cut in enumerate(plan["clips"]):
        src=local(cut["file"])
        start=float(cut.get("start",0))
        length=float(cut["seconds"])
        if not (0<=start and 0.3<=length<=60 and start+length<=float(probe(src)["format"]["duration"])+0.04):
            raise ValueError("Invalid trim")
        total+=length
        inputs.extend(["-ss",str(start),"-t",str(length),"-i",src])
        filters.extend([f"[{i}:v]setpts=PTS-STARTPTS,fps=30,scale=1080:1920:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p[v{i}]",
                        f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS,apad,atrim=duration={length}[a{i}]"])
        tracks.append(f"[v{i}][a{i}]")
    if not 15<=total<=60: raise ValueError("Expected 15-60 seconds")
    n=len(tracks)
    inputs.extend(["-i",local(plan["cover"])])
    filters.extend(["".join(tracks)+f"concat=n={n}:v=1:a=1[base][sound]",
                    f"[{n}:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1[poster]",
                    "[base][poster]overlay=enable='lt(t,1.6)':repeatlast=1[video]",
                    f"[sound]afade=t=out:st={total-0.25}:d=0.25[audio]"])
    run(*inputs,"-filter_complex_threads","3","-filter_complex",";".join(filters),"-map","[video]","-map","[audio]","-c:v","libx264","-threads","4","-preset","veryfast","-crf","17","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-movflags","+faststart",out)
    info=probe(out)
    v,a=info["streams"][:2]
    if (v["width"],v["height"],v["codec_name"],a["codec_name"])!=(1080,1920,"h264","aac") or max(abs(float(s["duration"])-total) for s in (v,a))>0.15:
        raise ValueError("Output failed QA")
    run("-xerror","-i",out,"-f","null","-")
    run("-i",out,"-vf",f"select='eq(n,0)+gte(t-prev_selected_t,{total/12:.4f})',scale=216:384,tile=4x3","-frames:v","1",out+".jpg")
    print("Validated",out,total)

if __name__=="__main__":
    edit(json.loads(Path(sys.argv[1]).read_text()),sys.argv[2])
