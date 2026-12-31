"""Local, frame-indexed reference inspection. No re-timing or network calls."""
import argparse
import csv
import json
import math
import os
import re
import shutil
import subprocess as sp
import tempfile
import wave
from decimal import Decimal
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HOME = Path.home()
ADDON = Path(os.getenv("MEMO_ADDON", Path(os.getenv("LOCALAPPDATA", HOME/"AppData/Local")) /
                            "Programs/Memo/resources/addon"))
MODEL = Path(os.getenv("MEMO_SMALL", Path(os.getenv("APPDATA", HOME/"AppData/Roaming")) /
                            "Memo/models/ggml-small.bin"))
OCR_MODELS = Path(os.getenv("RAPIDOCR_MODELS", ADDON/"ocr/paddle-model"))


def tool(name):
    if os.getenv(name.upper()):
        return os.environ[name.upper()]
    if name == "whisper_cli":
        bins = list((ADDON/"whisper/bin").glob("*/whisper-cli.exe"))
        if bins:
            return str(max(bins, key=lambda x: tuple(map(int, re.findall(r"\d+", x.parent.name)))))
    f = ADDON/("ocr/RapidOcrOnnx.exe" if name == "rapidocr" else "ffmpeg/"+name+".exe")
    return str(f) if f.is_file() else shutil.which(name.replace("_","-"))


def executable(name):
    p = tool(name)
    if not p or not Path(p).is_file():
        raise ValueError(f"Missing {name}. Set {name.upper()} to its executable path.")
    return p


def invoke(args, cwd=None):
    response = sp.run(args, cwd=cwd, stdin=sp.DEVNULL, capture_output=True)
    if response.returncode:
        raise ValueError(f"{Path(args[0]).name} failed ({response.returncode}): " +
                         (response.stderr or response.stdout)[-1200:].decode("utf-8","replace"))
    return response.stdout.decode("utf-8","replace")


def save(path, item):
    path.write_text(json.dumps(item,ensure_ascii=False,indent=2),encoding="utf-8")


def get(folder):
    info=json.loads((folder/"source.json").read_text(encoding="utf-8"))
    f=Path(info["file"])
    if [f.stat().st_size, f.stat().st_mtime_ns] != info["file_stamp"]:
        raise ValueError("Reference changed. Scan again in a new directory.")
    return info


def secs(v):
    return int(Decimal(str(v))*1000000) if v not in (None,"N/A") else None


def probe(src):
    cmd=[executable("ffprobe"),"-v","error","-of","json"]
    data=json.loads(invoke(cmd+["-show_streams","-show_format",str(src)]))
    v=next(s for s in data["streams"] if s["codec_type"]=="video" and
           not s.get("disposition",{}).get("attached_pic"))
    streams=[s for s in data["streams"] if s["codec_type"]=="audio"]
    fmt=data["format"]
    frames=json.loads(invoke(cmd+["-select_streams",str(v["index"]),"-show_frames",
        "-show_entries","frame=best_effort_timestamp_time,pts_time,duration_time,pkt_duration_time",
        str(src)]))["frames"]
    ts=[secs(f.get("best_effort_timestamp_time",f.get("pts_time"))) for f in frames]
    if not ts or None in ts or any(b<=a for a,b in zip(ts,ts[1:])):
        raise ValueError("Missing, duplicate or unordered presentation timestamps. Inspect source manually.")
    start=secs(fmt.get("start_time"))
    origin=min(ts[0],start) if start is not None else ts[0]
    ts=[x-origin for x in ts]
    frame_len=secs(frames[-1].get("duration_time",frames[-1].get("pkt_duration_time")))
    vend=secs(v.get("duration"))
    if vend:
        vend+=ts[0]
    end=vend if vend and vend>ts[-1] else ts[-1]+(frame_len or 0)
    if end<=ts[-1]:
        raise ValueError("Cannot establish last frame end. Check stream duration.")
    w,h=v["width"],v["height"]
    rotation=next((int(s["rotation"]) for s in v.get("side_data_list",[]) if "rotation" in s),0)
    sar=v.get("sample_aspect_ratio","1:1")
    if sar not in ("N/A","0:1","1:1") and ":" in sar:
        a,b=map(int,sar.split(":"))
        if a*b:
            w=round(w*a/b)
    if rotation%180:
        w,h=h,w
    audio=[{"index":s["index"],"lang":s.get("tags",{}).get("language"),
            "start_us":(secs(s.get("start_time")) if secs(s.get("start_time")) is not None else origin)-origin,
            "duration_us":secs(s.get("duration"))} for s in streams]
    info={"file":str(src),"file_stamp":[src.stat().st_size,src.stat().st_mtime_ns],
          "origin_us":origin,"container_us":secs(fmt.get("duration")),"video_end_us":end,
          "display_size":[w,h],"stream":v["index"],"avg_fps":v.get("avg_frame_rate"),
          "count":len(ts),"first_frame_us":ts[0],"audio":audio}
    return info,ts


def decode(info):
    return [executable("ffmpeg"),"-nostdin","-v","error","-xerror","-i",info["file"],
            "-map","0:"+str(info["stream"]),"-an","-sn","-dn"]


def grids(info,ts,folder):
    w,h=info["display_size"]
    scale=min(310/max(w,h),206/min(w,h))
    w,h=[max(2,2*round(z*scale/2)) for z in (w,h)]
    cell=max(168,w)+4
    cols,rows=(6,5) if w<=h else (5,6)
    per=cols*rows
    output=folder/"sheets"
    output.mkdir()
    try:
        font=ImageFont.truetype("consola.ttf",16)
    except OSError:
        font=ImageFont.load_default()
    cmd=decode(info)+["-vf",f"scale={w}:{h}:flags=area","-fps_mode","passthrough",
                      "-f","rawvideo","-pix_fmt","rgb24","pipe:1"]
    prev=None
    delta=[]
    spread=[]
    with sp.Popen(cmd,stdout=sp.PIPE,stderr=sp.DEVNULL) as proc:
        try:
            for i,t in enumerate(ts):
                raw=proc.stdout.read(w*h*3)
                if len(raw)!=w*h*3:
                    raise ValueError(f"Decoding stopped at frame {i} of {len(ts)}. Check FFmpeg/source.")
                tile=Image.frombytes("RGB",(w,h),raw)
                pix=np.asarray(tile.resize((72,72),Image.Resampling.BOX),dtype=np.int16)
                diff=np.abs(pix-prev).mean(2) if prev is not None else np.zeros((72,72))
                delta.append(float(diff.mean()))
                spread.append(float((diff>32).mean()))
                prev=pix
                j=i%per
                if j==0:
                    canvas=Image.new("RGB",(cols*cell,min(rows,math.ceil((len(ts)-i)/cols))*(h+25)),"#121315")
                    draw=ImageDraw.Draw(canvas)
                x=j%cols*cell
                y=j//cols*(h+25)
                canvas.paste(tile,(x+(cell-w)//2,y+22))
                draw.text((x+4,y+1),f"#{i:04d} {t/1e6:.4f}s",font=font,fill="#f1f2f2")
                if j==per-1 or i==len(ts)-1:
                    canvas.save(output/f"{i-j:06d}-{i:06d}.jpg",quality=91,subsampling=0)
            if proc.stdout.read(1) or proc.wait()!=0:
                raise ValueError("Decoded frame count disagrees with timing index. Do not assume CFR.")
        finally:
            if proc.poll() is None:
                proc.kill()
    candidates=[]
    with (folder/"frames.csv").open("w",newline="",encoding="utf-8") as handle:
        writer=csv.writer(handle)
        writer.writerow(["frame","pts_us","end_us","rgb_delta","changed_fraction","review_cut"])
        for i,(t,end,d,f) in enumerate(zip(ts,ts[1:]+[info["video_end_us"]],delta,spread)):
            near=delta[max(0,i-5):i]+delta[i+1:i+6]
            baseline=float(np.median(near)) if near else 0
            flag=(d>max(8,baseline*2.6) and f>.055) or (d>34 and f>.42)
            if flag:
                candidates.append(i)
            writer.writerow([i,t,end,round(d,3),round(f,4),int(flag)])
    return candidates


def soundtrack(info,folder,track):
    aud=info["audio"][track]
    wav=folder/"audio.wav"
    # Preserve the source clock, including any lead-in silence or internal gaps.
    filters=f"asetpts=PTS-({info['origin_us']}/1000000)/TB,aresample=16000:async=1:first_pts=0"
    invoke([executable("ffmpeg"),"-nostdin","-v","error","-xerror","-copyts","-i",info["file"],
            "-map","0:"+str(aud["index"]),"-af",filters,"-ac","1","-ar","16000","-c:a","pcm_s16le",str(wav)])
    with wave.open(str(wav),"rb") as handle, (folder/"levels.csv").open("w",newline="") as target:
        writer=csv.writer(target)
        writer.writerow(["start_ms","rms_dbfs","peak_dbfs"])
        info["wav_us"]=round(handle.getnframes()*1e6/16000)
        while raw:=handle.readframes(160):
            s=np.frombuffer(raw,dtype="<i2").astype(float)/32768
            rms,pk=np.sqrt((s*s).mean()),np.abs(s).max()
            writer.writerow([round((handle.tell()-len(s))/16),round(20*math.log10(max(rms,1e-6)),2),
                             round(20*math.log10(max(pk,1e-6)),2)])
    info["audio_track"]=track


def scan(a):
    src=a.video.resolve(strict=True)
    if a.out.exists() and any(a.out.iterdir()):
        raise ValueError("Use an empty work directory for each scan.")
    info,ts=probe(src)
    a.out.mkdir(parents=True,exist_ok=True)
    info["review_cuts"]=grids(info,ts,a.out)
    info["sheet_count"]=len(list((a.out/"sheets").glob("*.jpg")))
    if info["audio"]:
        if not 0<=a.track<len(info["audio"]):
            raise ValueError("Audio track number out of range.")
        try:
            soundtrack(info,a.out,a.track)
        except (ValueError,OSError,wave.Error) as e:
            info["audio_error"]=str(e)
    save(a.out/"source.json",info)
    print(json.dumps(info,ensure_ascii=False,indent=2))
    if a.asr and info["audio"] and "audio_error" not in info:
        speech(a)


def speech(a):
    info=get(a.out)
    if "audio_track" not in info:
        raise ValueError("No decoded audio. Check source.json.")
    if not MODEL.is_file():
        raise ValueError("Memo small model not found. Set MEMO_SMALL.")
    with tempfile.TemporaryDirectory(dir=a.out) as d:
        invoke([executable("whisper_cli"),"-ng","-m",str(MODEL),"-l",a.lang,
                "-f",str((a.out/"audio.wav").resolve()),"-oj","-of","words"],cwd=d)
        data=json.loads((Path(d)/"words.json").read_text(encoding="utf-8"))
    result={"model":MODEL.name,"language":data["result"]["language"],"segments":data["transcription"]}
    save(a.out/"speech.json",result)
    print(json.dumps(result,ensure_ascii=False))


def recognize(img,folder):
    if not OCR_MODELS.is_dir():
        raise ValueError("Missing RapidOCR models directory. Set RAPIDOCR_MODELS.")
    with tempfile.TemporaryDirectory(dir=folder) as d:
        img.save(Path(d)/"input.png")
        logs=invoke([executable("rapidocr"),"-d",str(OCR_MODELS),"-1","det.onnx",
                    "-2","cls.onnx","-3","rec.onnx","-4","ppocr_keys_v1.txt",
                    "-i","input.png","-p","50","-G","-1"],cwd=d)
        result=Path(d)/"input.png-result.txt"
        if result.exists():
            logs=result.read_text(encoding="utf-8",errors="replace")
    if "End detect" not in logs and "textLine[" not in logs:
        raise ValueError("RapidOCR did not report a completed run: "+logs[-220:])
    lines=[]
    for key,text in re.findall(r"(?m)^textLine\[(\d+)\]\((.*?)\)\r?$",logs):
        if not text.strip():
            continue
        box=re.search(rf"TextBox\[{key}\].*",logs)
        coords=[[int(x)-50,int(y)-50] for x,y in re.findall(r"x:\s*(-?\d+),\s*y:\s*(-?\d+)",box[0])] if box else []
        scores=re.search(rf"textScores\[{key}\]"+r"\{(.*?)\}",logs)
        values=[float(v) for v in scores[1].split(",") if v.strip()] if scores else []
        lines.append({"text":text,"quad_crop_px":coords,"min_char_score":round(min(values),3) if values else None})
    return lines


def indexes(spec,count):
    chosen=set()
    for item in spec.split(","):
        if not re.fullmatch(r"\d+(-\d+)?",item):
            raise ValueError("Use 0-based numbers, e.g. 0,4-8,11.")
        bounds=list(map(int,item.split("-")))
        if not 0<=bounds[0]<=bounds[-1]<count:
            raise ValueError(f"Frame {item} outside 0..{count-1} or invalid order")
        chosen.update(range(bounds[0],bounds[-1]+1))
    return sorted(chosen)


def detail(a):
    info=get(a.out)
    chosen=indexes(a.frames,info["count"])
    with (a.out/"frames.csv").open(encoding="utf-8") as handle:
        rows=list(csv.DictReader(handle))
    dest=a.out/"detail"
    dest.mkdir(exist_ok=True)
    crop=list(map(int,a.crop.split(","))) if a.crop else None
    suffix="_"+a.crop.replace(",","_") if crop else ""
    keys=[]
    last=-2
    for n in chosen:
        if n==last+1:
            keys[-1][-1]=n
        else:
            keys.append([n,n])
        last=n
    expr="+".join(f"between(n,{i},{j})" for i,j in keys)
    if len(expr)>28000:
        raise ValueError("Split the request into smaller ranges.")
    with tempfile.TemporaryDirectory(dir=dest) as d:
        invoke(decode(info)+["-vf",f"select='{expr}'","-fps_mode","passthrough",
               "-frames:v",str(len(chosen)),"-threads","2","-start_number","0",str(Path(d)/"%06d.png")])
        if len(list(Path(d).glob("*.png")))!=len(chosen):
            raise ValueError("Detail frame count mismatch.")
        for j,n in enumerate(chosen):
            key=f"{n:06d}"+suffix
            with Image.open(Path(d)/f"{j:06d}.png") as raw:
                if crop and (len(crop)!=4 or not 0<=crop[0]<crop[2]<=raw.width or not 0<=crop[1]<crop[3]<=raw.height):
                    raise ValueError(f"Use left,top,right,bottom within {raw.size}")
                img=raw.crop(crop) if crop else raw
                img.save(dest/(key+".png"))
                if a.ocr:
                    item={"frame":n,"pts_us":int(rows[n]["pts_us"]),"crop":crop,
                          "lines":recognize(img,dest)}
                    save(dest/(key+".json"),item)
                    print(json.dumps(item,ensure_ascii=False))
    print(f"Saved {len(chosen)} source frames in {dest}")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    sub.add_parser("doctor")
    s=sub.add_parser("scan")
    s.add_argument("video",type=Path)
    s.add_argument("out",type=Path)
    s.add_argument("--track",type=int,default=0)
    s.add_argument("--asr",action="store_true")
    t=sub.add_parser("speech")
    t.add_argument("out",type=Path)
    for p in (s,t):
        p.add_argument("--lang",default="auto")
    z=sub.add_parser("detail")
    z.add_argument("out",type=Path)
    z.add_argument("--frames",required=True)
    z.add_argument("--crop")
    z.add_argument("--ocr",action="store_true")
    a=parser.parse_args()
    if a.action=="doctor":
        for k in ("ffmpeg","ffprobe","whisper_cli","rapidocr"):
            print(k,tool(k) or "missing")
        print("Whisper small",MODEL,MODEL.is_file())
        print("RapidOCR models",OCR_MODELS,all((OCR_MODELS/n).is_file() for n in
              ("det.onnx","rec.onnx","cls.onnx","ppocr_keys_v1.txt")))
    else:
        {"scan":scan,"detail":detail,"speech":speech}[a.action](a)


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,StopIteration,KeyError) as e:
        raise SystemExit(f"Inspection incomplete: {e or 'missing video stream'}")
