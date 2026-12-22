"""Offline check of the music-video choice."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "shadetube", "app"))
import videopick as v

failures = 0
def check(name, ok):
    global failures
    print(("ok   " if ok else "FAIL ") + name)
    failures += 0 if ok else 1

def c(id, title, artist="Daft Punk", views="1M views", d=250, vt="MUSIC_VIDEO_TYPE_UGC", **k):
    return {"videoId": id, "title": title, "artists": [{"name": artist}], "views": views, "duration_seconds": d, "videoType": vt, **k}

check("views parsing", v.views("1.2B views") == 1_200_000_000 and v.views("345M") == 345_000_000 and v.views("12,345 views") == 12345 and v.views(None) == 0)
cands = [c("lyr", "Daft Punk - Get Lucky (Lyric Video)", views="900M views"),
         c("off", "Daft Punk - Get Lucky (Official Video)", views="700M views", vt=v.OMV),
         c("viz", "Get Lucky (Visualizer)", views="80M views"),
         c("cov", "Get Lucky cover by someone", artist="Someone", views="5M views")]
check("official video beats a more-viewed lyric video", v.pick(cands, "Get Lucky", "Daft Punk", 248)["videoId"] == "off")
check("no official one: most viewed non-lyric wins", v.pick([c("a", "Get Lucky - Daft Punk", views="3M views"), c("b", "Get Lucky Daft Punk fan video", views="40M views"), c("l", "Get Lucky lyrics", views="900M views")], "Get Lucky", "Daft Punk", 248)["videoId"] == "b")
ly = [c("l", "Get Lucky (Lyric Video)", views="5M views"), c("m", "Get Lucky [Official Audio]", views="9M views"), c("r", "Get Lucky reaction", views="99M views")]
check("strict pick skips lyric videos", v.pick(ly, "Get Lucky", "Daft Punk", 248) is None)
check("fallback: most viewed lyric/audio video, never a reaction", v.pick_best(ly, "Get Lucky", "Daft Punk", 248)["videoId"] == "m")
check("real video still wins over lyric fallback", v.pick_best(cands, "Get Lucky", "Daft Punk", 248)["videoId"] == "off")
check("a song that is called Live keeps its live video", v.pick([c("x", "Live Forever - Oasis", artist="Oasis")], "Live Forever", "Oasis", 250)["videoId"] == "x")
check("wrong length is skipped", v.pick([c("long", "Get Lucky (Official Video)", d=600, vt=v.OMV)], "Get Lucky", "Daft Punk", 248) is None)
check("YouTube Music's own official link wins", v.pick([c("own", "Get Lucky", views="", trusted=True, vt=v.OMV), c("big", "Get Lucky (Official Video)", views="2B views", vt=v.OMV)], "Get Lucky", "Daft Punk", 248)["videoId"] == "own")
check("'Alive' isn't 'live'", v.pick([c("a", "Stayin' Alive (Official Video)", artist="Bee Gees", vt=v.OMV)], "Stayin' Alive", "Bee Gees", 250)["videoId"] == "a")
check("'Lyrics' caught as lyric", v.is_bad("Song (Lyrics)", "Song") and not v.is_bad("Song (Lyrics)", "Lyrics"))
print("\n%d failure(s)" % failures)
sys.exit(1 if failures else 0)
