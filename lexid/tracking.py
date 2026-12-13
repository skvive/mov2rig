"""Associate precomputed person detections into MOV2RIG anchor tracks.

Optional local clothing color histograms assist within-clip association. Review all ambiguous
and missing intervals before using anchors for pose capture.
"""
import argparse
from functools import lru_cache
import json
import math
from pathlib import Path

from .preflight import anchors_valid, unique_object


def associate(data, people, max_gap=5, gate=0.8, ambiguity=0.12):
    """Input: consecutive frame lists of [pelvis_x, pelvis_y, standing_height].
    Initialize IDs left-to-right at frame zero. Never create replacement IDs.
    """
    if type(people) is not int or not 1 <= people <= 4:
        raise ValueError("people must be 1..4")
    if type(max_gap) is not int or max_gap < 0:
        raise ValueError("max_gap must be nonnegative")
    if not math.isfinite(gate) or gate <= 0 or not math.isfinite(ambiguity) or ambiguity < 0:
        raise ValueError("invalid gate or ambiguity")
    if not isinstance(data, list) or not data:
        raise ValueError("expected nonempty frame list")
    for frame in data:
        if not isinstance(frame, list) or len(frame) > 8:
            raise ValueError("expected at most eight detections per frame")
        for point in frame:
            if not isinstance(point, list) or len(point) not in (3,4) or any(
                type(v) not in (float, int) or not math.isfinite(v) for v in point[:3]
            ) or point[2] < 32:
                raise ValueError("invalid detection")
            if len(point)==4 and (not isinstance(point[3],list) or len(point[3])!=24 or any(type(v) not in (int,float) or not math.isfinite(v) or v<0 for v in point[3]) or abs(sum(point[3])-1)>0.001):
                raise ValueError("invalid appearance histogram")
    if len(data[0]) != people:
        raise ValueError("first frame must contain exactly the selected performers")
    ids = [chr(65+i) for i in range(people)]
    initial = dict(zip(ids, sorted(data[0], key=lambda p: (p[0], p[1]))))
    tracks = {key: [[0, *point[:3]]] for key,point in initial.items()}
    appearance = {key: point[3] for key,point in initial.items() if len(point)==4}
    issues = []
    if any(abs(a[0]-b[0]) < ambiguity*min(a[2],b[2])
           for a,b in zip(sorted(data[0]), sorted(data[0])[1:])):
        issues.append({"frame": 0, "type": "ambiguous_initial_order"})
    for frame, detections in enumerate(data[1:], 1):
        costs = []
        for key in ids:
            history = tracks[key]
            t,x,y,h = history[-1]
            dt = frame-t
            if dt > max_gap+1:
                costs.append([None]*len(detections))
                continue
            vx = vy = 0.0
            if len(history) > 1:
                old,ox,oy,_ = history[-2]
                vx,vy = (x-ox)/(t-old), (y-oy)/(t-old)
            px,py = x+vx*dt,y+vy*dt
            row = []
            for detection in detections:
                dx,dy,dh = detection[:3]
                distance = math.hypot(dx-px,dy-py)/h
                score = distance + 0.35*abs(math.log(dh/h))
                if score <= gate and key in appearance and len(detection)==4:
                    score += 0.45 * sum(abs(a-b) for a,b in zip(appearance[key], detection[3])) / 2
                row.append(score if score <= gate else None)
            costs.append(row)

        # Keep two best distinct one-to-one assignments, including missed tracks.
        @lru_cache(None)
        def best(i, mask):
            if i == people:
                return [(0.0, ())]
            options = [(gate+0.05+cost, (-1,)+tail)
                       for cost,tail in best(i+1,mask)]
            for j, score in enumerate(costs[i]):
                if score is not None and not (mask & (1<<j)):
                    options.extend((score+cost,(j,)+tail)
                                   for cost,tail in best(i+1,mask | (1<<j)))
            return sorted(options)[:2]

        ranked = best(0,0)
        score, assignment = ranked[0]
        uncertain = len(ranked)>1 and ranked[1][0]-score <= ambiguity
        if uncertain:
            issues.append({"frame": frame, "type": "ambiguous_assignment"})
        for key,j in zip(ids,assignment):
            if j < 0:
                issues.append({"frame": frame, "type": "missing", "track": key})
            else:
                tracks[key].append([frame,*detections[j][:3]])
                if not uncertain and len(detections[j])==4:
                    feature = detections[j][3]
                    previous = appearance.get(key,feature)
                    appearance[key] = [0.9*a+0.1*b for a,b in zip(previous,feature)]
        unused = len(detections)-sum(j>=0 for j in assignment)
        if unused:
            issues.append({"frame": frame, "type": "unassigned_detections", "count": unused})
    anchors_valid(tracks,len(data))
    return {"anchors":tracks,"frames":len(data),"review_required":bool(issues),"issues":issues}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("detections",type=Path)
    parser.add_argument("--people",type=int,required=True)
    parser.add_argument("--max-gap",type=int,default=5)
    parser.add_argument("--out",type=Path,required=True,help="new JSON review report (not capture-ready if flagged)")
    args=parser.parse_args()
    try:
        data=json.loads(args.detections.read_text(encoding="utf-8-sig"),object_pairs_hook=unique_object)
        result=associate(data,args.people,args.max_gap)
        with args.out.open("x",encoding="utf-8") as f:
            json.dump(result,f,indent=2,allow_nan=False)
            f.write("\n")
    except (OSError,ValueError,OverflowError) as exc:
        parser.exit(1,str(exc)+"\n")
    return 2 if result["review_required"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
