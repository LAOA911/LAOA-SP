"""Turn reviewed shot boundaries into consecutive prompt windows. All times in microseconds."""
from pathlib import Path
import argparse
import bisect
import csv
import json
from decimal import Decimal


def parse_ids(xs,count):
    if xs=="none":
        return []
    ids=[int(s) for s in xs.split(",")]
    if not ids or not 0<ids[0]<=ids[-1]<count or ids!=sorted(set(ids)):
        raise ValueError(f"Use ordered, unique 0-based start frames in [1,{count-1}], or none.")
    return ids


def plan(pts,end,cuts,rests,limit,origin=0):
    if not pts or pts[0]<0 or end<=pts[-1] or any(b<=a for a,b in zip(pts,pts[1:])) or limit<=0:
        raise ValueError("Check source PTS, duration and maximum length.")
    boundaries=[pts[i] for i in cuts]
    stills=[pts[i] for i in rests]
    segments=[]
    # Use the whole timeline. A locally attractive early cut can create a
    # second, unnecessary segment if the next shot is longer than the limit.
    stops=[origin]
    for t in [x for x in pts if x>origin]+[end]:
        if t-stops[-1]>limit:
            # Unusually long held frame, e.g. a static slide.
            n=(t-stops[-1]+limit-1)//limit
            base=stops[-1]
            stops.extend(base+(t-base)*k//n for k in range(1,n))
        stops.append(t)
    if end-origin<=limit:
        windows=[(origin,end)]
    else:
        cut_set=set(boundaries)
        safe=cut_set.union(stills)
        # Minimize moving joins, then in-shot joins, then total parts.
        # Among ties avoid a nearly empty prompt (e.g. a one-frame tail).
        soft_min=min(3_000_000,limit//3)
        scores=[(0,0,0,0)]
        back=[None]
        for j in range(1,len(stops)):
            t=stops[j]
            step=(int(t<end and t not in safe),int(t<end and t not in cut_set))
            minimum=bisect.bisect_left(stops,t-limit,0,j)
            best=None
            prev=None
            for i in range(j-1,minimum-1,-1):
                a,b,c,d=scores[i]
                cost=(a+step[0],b+step[1],c+1,d+max(0,soft_min-(t-stops[i]))**2)
                if best is None or cost<best:
                    best,prev=cost,i
            back.append(prev)
            scores.append(best)
        j=len(stops)-1
        windows=[]
        while j:
            i=back[j]
            windows.append((stops[i],stops[j]))
            j=i
        windows.reverse()
    for start,stop in windows:
        spans=[]
        edges=[start]+[x for x in boundaries if start<x<stop]+[stop]
        for a,b in zip(edges,edges[1:]):
            first=bisect.bisect_right(pts,a)-1
            last=bisect.bisect_left(pts,b)-1
            spans.append({"shot":1+bisect.bisect_right(boundaries,a),
                          "frame_first":first if first>=0 else None,
                          "frame_last":last if last>=0 else None,
                          "source_us":[a,b],"local_us":[a-start,b-start]})
        join="end" if stop==end else ("cut" if stop in boundaries else
             ("pause_continuation" if stop in stills else
              ("continuous" if stop in pts else "within_hold")))
        segments.append({"part":len(segments)+1,"duration_us":stop-start,"join_after":join,"spans":spans})
    return segments


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("--cuts",required=True,help="Verified next-shot first frame numbers, or none")
    p.add_argument("--rests",default="none",help="Safe continuation frames within shots")
    p.add_argument("--limit",type=Decimal,default=Decimal("15"))
    p.add_argument("--end",type=Decimal,help="Verified original end, in seconds, e.g. for an audio tail")
    a=p.parse_args()
    info=json.loads((a.folder/"source.json").read_text(encoding="utf-8"))
    with (a.folder/"frames.csv").open(encoding="utf-8") as file:
        pts=[int(r["pts_us"]) for r in csv.DictReader(file)]
    if len(pts)!=info["count"]:
        raise ValueError("Incomplete frame index")
    end=info["video_end_us"]
    container=info["container_us"]
    if a.end is not None:
        end=int(a.end*1000000)
    elif pts[0] or (container and abs(container-end)>2000) or info.get("wav_us",0)>end+50000:
        raise ValueError("Inspect leading/trailing media, then set --end to the verified original duration.")
    cuts=parse_ids(a.cuts,len(pts))
    rests=parse_ids(a.rests,len(pts))
    parts=plan(pts,end,cuts,rests,int(a.limit*1000000))
    result={"start_us":0,"end_us":end,"first_video_us":pts[0],"video_end_us":info["video_end_us"],
            "shots":1+len(cuts),"parts":parts}
    path=a.folder/"segments.json"
    path.write_text(json.dumps(result,indent=2),encoding="utf-8")
    for part in parts:
        print(f"Part {part['part']}   {part['duration_us']/1e6:.6f}s   -> {part['join_after']}")
        for row in part["spans"]:
            s,t=row["source_us"]
            x,y=row["local_us"]
            print(f"  shot {row['shot']}  frames {row['frame_first']}..{row['frame_last']}  "
                  f"source {s/1e6:.6f}-{t/1e6:.6f}  local {x/1e6:.6f}-{y/1e6:.6f}")


if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError) as e:
        raise SystemExit(str(e))
