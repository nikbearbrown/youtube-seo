from __future__ import annotations
import argparse, csv, json, math, re
from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import median
from urllib.parse import urlsplit

SOURCES = {"browse", "suggested", "search", "shorts_feed", "external", "other"}
VISIBLE = {"public", "unlisted", "private"}
REVIEW = {"superseded", "duplicate", "dated", "off_topic", "limited_link_audience"}
FORMATS = {"long", "short", "live"}
ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
WINDOW = re.compile(r"^(first|trailing)_(7|28|90)_days$")

def channel_id(value, channel_map=None):
    # Explicit maps are supplied/reviewed by the channel owner, never inferred.
    if ID.fullmatch(value):
        return value
    alias=value
    if value.startswith("https://"):
        u=urlsplit(value)
        if u.netloc not in {"youtube.com","www.youtube.com","m.youtube.com"} or u.query or u.fragment:
            raise ValueError("Expected a plain YouTube channel URL")
        path=u.path.strip("/").split("/")
        if len(path)==2 and path[0]=="channel" and ID.fullmatch(path[1]):
            return path[1]
        if len(path)!=1 or not path[0].startswith("@"):
            raise ValueError("Expected a YouTube channel URL or handle")
        alias=path[0]
    if not alias.startswith("@") or len(alias)<2 or not isinstance(channel_map,dict):
        raise ValueError("A handle requires a reviewed --channel-map or a canonical /channel/ URL")
    matches={v for k,v in channel_map.items() if k.casefold()==alias.casefold() and isinstance(v,str)}
    if len(matches)!=1 or not ID.fullmatch(next(iter(matches))):
        raise ValueError("Handle is missing or ambiguous in --channel-map")
    return next(iter(matches))

def read(path, fields):
    with open(path, newline="", encoding="utf-8-sig") as f:
        r = csv.DictReader(f)
        if not r.fieldnames or len(set(r.fieldnames)) != len(r.fieldnames) or not set(fields) <= set(r.fieldnames):
            raise ValueError(f"{path}: missing or duplicate column names; expected {fields}")
        rows = list(r)
        if any(None in row or any(v is None for v in row.values()) for row in rows):
            raise ValueError(f"{path}: ragged CSV row")
        return rows

def number(row, name, maximum=None, integer=False):
    s = row[name].strip()
    if not s:
        return None
    v = float(s)
    if not math.isfinite(v) or v < 0 or (maximum is not None and v > maximum) or (integer and int(v) != v):
        raise ValueError(f"Invalid {name} for {row['video_id']}")
    return int(v) if integer else v

def midrank(v, peers):
    return (sum(x < v for x in peers) + 0.5*sum(x == v for x in peers))/len(peers)

def age_band(days):
    return next((name for cutoff,name in [(28,"0–27d"),(90,"28–89d"),(365,"90–364d")] if days<cutoff),"365d+")

def analyze(channel, catalog_file, analytics_file, min_peers=5, views_floor=50, impression_floor=500):
    cat_fields = "channel_id video_id title visibility format published_on topic visibility_reason replacement_video_id".split()
    metric_fields = "channel_id video_id window window_end source views impressions ctr_pct avg_view_pct watch_minutes".split()
    cat = {}
    for r in read(catalog_file,cat_fields):
        if r["channel_id"] != channel:
            continue
        vid=r["video_id"]
        if not ID.fullmatch(vid) or vid in cat or r["visibility"] not in VISIBLE or r["format"] not in FORMATS:
            raise ValueError("Bad or duplicate catalog identity: "+vid)
        if r["visibility"]=="public" and not r["published_on"]:
            raise ValueError("Missing public publish date: "+vid)
        r["date"]=date.fromisoformat(r["published_on"]) if r["published_on"] else None
        r["topic"]=r["topic"].strip()
        r["visibility_reason"]=r["visibility_reason"].strip()
        if r["visibility_reason"] and r["visibility_reason"] not in REVIEW:
            raise ValueError("Unrecognized editor-supplied reason: "+vid)
        cat[vid]=r
    if not cat:
        raise ValueError("No videos for the requested channel; verify channel_id")
    groups=defaultdict(list)
    seen=set()
    window_end_by_window={}
    excluded=0
    too_new=[]
    for r in read(analytics_file,metric_fields):
        if r["channel_id"]!=channel:
            continue
        vid,source,window=r["video_id"],r["source"],r["window"]
        if vid not in cat or source not in SOURCES or not WINDOW.fullmatch(window):
            raise ValueError("Unknown video, source or window: "+vid)
        end=date.fromisoformat(r["window_end"])
        kind,days,_=window.split("_")
        days=int(days)
        k=(vid,window,source)
        if k in seen:
            raise ValueError("Duplicate analytics unit: "+str(k))
        seen.add(k)
        row=cat[vid]
        if row["visibility"]!="public":
            excluded+=1
            continue
        age=(end-row["date"]).days
        # Intervals are inclusive: day 0 through day days-1.
        if age<days-1:
            too_new.append({"video_id":vid,"title":row["title"],"window":window,"source":source,
                            "window_end":end.isoformat(),"days_available":max(age+1,0),"days_required":days})
            continue
        if kind=="first" and age!=days-1:
            raise ValueError("Analytics window is misaligned: "+vid)
        if kind=="trailing":
            if window in window_end_by_window and window_end_by_window[window]!=end:
                raise ValueError("Trailing windows must have the same end date")
            window_end_by_window[window]=end
        values={n:number(r,n,100 if n=="ctr_pct" else None,n in {"views","impressions"}) for n in ["views","impressions","ctr_pct","avg_view_pct","watch_minutes"]}
        if values["impressions"] is not None and values["ctr_pct"] is not None and not values["impressions"] and values["ctr_pct"]:
            raise ValueError("CTR with zero impressions: "+vid)
        group=(row["format"],window,source, "same post-publish age" if kind=="first" else age_band(age))
        groups[group].append((vid,values,end.isoformat()))
    proposals=[]; observations=[]; topics=defaultdict(dict)
    for (fmt,window,source,age),records in sorted(groups.items()):
        for vid,v,end in records:
            peers=[x for other,x,_ in records if other!=vid and (x["views"] or 0)>=views_floor and x["avg_view_pct"] is not None]
            row=cat[vid]
            obs={"video_id":vid,"title":row["title"],"format":fmt,"source":source,"window":window,"window_end":end,"age_band":age,**v,"retention_peer_n":len(peers)}
            observations.append(obs)
            if (v["views"] or 0)<views_floor or v["avg_view_pct"] is None or len(peers)<min_peers:
                obs["assessment"]="insufficient comparable evidence"
                continue
            rp=midrank(v["avg_view_pct"],[x["avg_view_pct"] for x in peers])
            imps=v["impressions"] or 0
            eligible_ctrs=[x["ctr_pct"] for x in peers if (x["impressions"] or 0)>=impression_floor and x["ctr_pct"] is not None]
            cp=midrank(v["ctr_pct"],eligible_ctrs) if source in {"browse","suggested","search"} and imps>=impression_floor and len(eligible_ctrs)>=min_peers and v["ctr_pct"] is not None else None
            obs.update(retention_percentile=round(rp,3),ctr_percentile=round(cp,3) if cp is not None else None,
                       median_peer_avg_view_pct=median(x["avg_view_pct"] for x in peers),
                       median_peer_ctr_pct=median(eligible_ctrs) if cp is not None else None,
                       ctr_peer_n=len(eligible_ctrs) if cp is not None else None)
            reach=midrank(v["views"],[x["views"] for x in peers])
            priority=round(100*(.7*rp+.3*reach),1)
            if rp<.30 and reach>=.50:
                action="review_opening"
                why="Relatively high reach but low retention; inspect the footage before diagnosing the opening."
            elif rp>=.65 and cp is not None and cp<=.30:
                action="test_packaging"
                why="Strong relative retention and low relative CTR with comparable impressions."
            elif rp>=.65 and reach>=.50:
                action="consider_promotion"
                why="Strong relative retention and at least mid-cohort reach."
            else:
                action="monitor"
                why="No clear promotion or editing signal in this comparison."
            obs["assessment"]=action
            if action!="monitor":
                proposals.append({**obs,"action":action,"priority":priority,"reason":why})
            if row["topic"]:
                # Keep repeated snapshots or source rows from inflating video count.
                previous=topics[(row["topic"],fmt)].get(vid)
                anchor=(window=="first_28_days",v["views"],source,window)
                if previous is None or anchor>previous[0]:
                    topics[(row["topic"],fmt)][vid]=(anchor,rp,reach)
    order={"consider_promotion":0,"test_packaging":1,"review_opening":2}
    proposals.sort(key=lambda x:(order[x["action"]],-x["priority"],x["video_id"],x["source"],x["window"]))
    selected=[]; selected_ids=set()
    for p in proposals:
        if p["video_id"] not in selected_ids:
            selected.append(p)
            selected_ids.add(p["video_id"])
    ideas=[]
    for (topic,fmt),videos in topics.items():
        if len(videos)<2:
            continue
        r=median(x[1] for x in videos.values())
        reach=median(x[2] for x in videos.values())
        if r<.60 or reach<.45:
            continue
        ideas.append({"topic":topic,"format":fmt,"videos":sorted(videos),"n_videos":len(videos),
                      "median_retention_percentile":round(r,3),"median_reach_percentile":round(reach,3),
                      "brief":f"Make one {fmt} follow-up on {topic}: answer a different viewer question with a concrete demonstration. Validate that question with Search terms or comments before filming."})
    ideas.sort(key=lambda x:(-x["median_retention_percentile"],-x["n_videos"],x["topic"]))
    visibility=[]
    for vid,r in sorted(cat.items()):
        reason=r["visibility_reason"]
        if r["visibility"]=="unlisted" or not reason:
            continue
        if r["visibility"]=="private" and reason!="limited_link_audience":
            continue
        replacement=r["replacement_video_id"]
        replacement_ok=bool(replacement and replacement!=vid and replacement in cat and cat[replacement]["visibility"]=="public")
        checks=["Confirm rights, disclosure and intended audience",
                "Check embeds, playlists (including public playlists), course links and shared URLs",
                "Record reason, replacement (if any), and rollback visibility; obtain explicit approval"]
        if r["visibility"]=="private":
            checks.insert(0,"Confirm this file may be shared with anyone who obtains the URL")
        if reason in {"duplicate","superseded"} and not replacement_ok:
            checks.insert(0,"Confirm a different public replacement before changing visibility")
        visibility.append({"video_id":vid,"title":r["title"],"current":r["visibility"],"proposed":"unlisted",
                           "reason":reason,"replacement_video_id":replacement or None,
                           "state":"review only; no change made","checks":checks})
    observed={o["video_id"] for o in observations}|{x["video_id"] for x in too_new}
    covered={o["video_id"] for o in observations if o["assessment"]!="insufficient comparable evidence"}
    return {"channel_id":channel,"coverage":{"catalog_videos":len(cat),
            "public_videos":sum(x["visibility"]=="public" for x in cat.values()),
            "public_with_analytics":len(observed),"public_with_comparable_evidence":len(covered),
            "public_without_analytics":sorted(k for k,r in cat.items() if r["visibility"]=="public" and k not in observed),
            "nonpublic_analytics_rows_excluded":excluded,
            "excluded_window_too_short":too_new},
            "thresholds":{"comparable_peers":min_peers,"views":views_floor,"registered_impressions":impression_floor,
                          "note":"Pilot heuristics, not causal estimates or YouTube platform thresholds."},
            "recommendations":selected,"all_candidate_signals":proposals,"what_to_make":ideas,
            "unlisted_review":visibility,"evidence":observations}

def markdown(r):
    esc=lambda x:str(x).replace("|","&#124;").replace("\n"," ").replace("\r"," ")
    lines=["# Channel review: "+esc(r["channel_id"]),"","Private working report. No visibility, metadata or publishing changes.","",
           "## Coverage","",*[f"- {k.replace('_',' ')}: {esc(v)}" for k,v in r["coverage"].items() if k!="excluded_window_too_short"], "",
           "## Excluded (window too short)","",
           *([f'- **{esc(x["title"])}** ({esc(x["video_id"])}): {x["days_available"]} of {x["days_required"]} days available ({esc(x["window"])}, {esc(x["source"])}, ending {x["window_end"]}).' for x in r["coverage"]["excluded_window_too_short"]] or ["None."]), "",
           "## What to promote, test, or fix","","| Video | Recommendation | Comparison | Why |","|---|---|---|---|"]
    for x in r["recommendations"]:
        lines.append("| "+" | ".join(map(esc,[x["title"],x["action"],f'{x["source"]} / {x["window"]} / {x["age_band"]} / {x["retention_peer_n"]} peers',x["reason"]]))+" |")
    if not r["recommendations"]: lines.append("| — | Not enough evidence for a recommendation | — | — |")
    lines+=["","## What to make next",""]
    lines += [f'- **{esc(x["topic"])} ({esc(x["format"])}):** {esc(x["brief"])} Evidence: {x["n_videos"]} comparable videos ({esc(", ".join(x["videos"]))}).' for x in r["what_to_make"]] or ["No repeatable topic signal yet. Review audience questions before pitching a topic."]
    lines+=["","## Unlisted review","","Low views alone never qualify a video. Unlisted links can be shared. Private → unlisted widens access.",""]
    lines += [f'- **{esc(x["title"])}** ({esc(x["video_id"])}): {x["current"]} → unlisted, {x["reason"]}. '+ "; ".join(x["checks"])+"." for x in r["unlisted_review"]] or ["No editor-flagged candidates."]
    lines+=["","## Interpretation","","Scores are heuristic within source, format and comparable time window. Never compare these percentiles to external channel benchmarks. Use the JSON for denominators and other source signals. Missing data is not zero. No causal or virality claim."]
    return "\n".join(lines)+"\n"

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--channel",required=True,help="Exact channel ID, canonical YouTube channel URL, or mapped @handle")
    p.add_argument("--channel-map",type=Path,help="Optional reviewed JSON mapping from @handle to channel ID")
    p.add_argument("--catalog",required=True,type=Path)
    p.add_argument("--analytics",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path,help="New output directory")
    p.add_argument("--min-peers",type=int,default=5)
    p.add_argument("--min-views",type=int,default=50)
    p.add_argument("--min-impressions",type=int,default=500)
    a=p.parse_args()
    if min(a.min_peers,a.min_views,a.min_impressions)<1: p.error("thresholds must be positive")
    try:
        mapping=json.loads(a.channel_map.read_text(encoding="utf-8")) if a.channel_map else None
        target=channel_id(a.channel,mapping)
        r=analyze(target,a.catalog,a.analytics,a.min_peers,a.min_views,a.min_impressions)
        a.out.mkdir(parents=True,exist_ok=False)
        (a.out/"channel-review.json").write_text(json.dumps(r,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        (a.out/"channel-review.md").write_text(markdown(r),encoding="utf-8")
    except (ValueError,OSError) as e:
        p.exit(2,f"{e}\n")

if __name__ == "__main__":
    main()

