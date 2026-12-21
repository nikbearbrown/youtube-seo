import csv, tempfile, unittest
from pathlib import Path
from youtube_seo import analyze, channel_id, markdown, midrank

class Tests(unittest.TestCase):
    def setUp(self):
        self.c="UC-fictional-channel"; self.cat=Path("examples/catalog.csv");self.ana=Path("examples/analytics.csv")
    def run_example(self):
        return analyze(self.c,self.cat,self.ana)
    def test_channel_selector(self):
        self.assertEqual(channel_id("https://www.youtube.com/channel/UCabc"), "UCabc")
        self.assertEqual(channel_id("https://youtube.com/@EXAMPLE",{"@example":"UCabc"}), "UCabc")
        with self.assertRaises(ValueError):
            channel_id("https://example.com/channel/UCabc")
        with self.assertRaises(ValueError):
            channel_id("@example",{"@example":"UCabc","@Example":"UCxyz"})
    def test_catalog_and_missing(self):
        d=self.run_example()
        self.assertEqual(d["coverage"]["catalog_videos"],13)
        self.assertEqual(d["coverage"]["public_without_analytics"],["thin"])
        self.assertEqual(d["coverage"]["nonpublic_analytics_rows_excluded"],1)
    def test_expected_actions_and_no_playlist(self):
        d=self.run_example()
        a={v["video_id"]:v["action"] for v in d["recommendations"]}
        self.assertEqual(a["hero"],"consider_promotion")
        self.assertEqual(a["package"],"test_packaging")
        self.assertEqual(a["hook"],"review_opening")
        self.assertNotIn("short",a)
        self.assertNotIn("low",a)
        self.assertNotIn("limited",a)
    def test_topic_support(self):
        d=self.run_example()
        self.assertIn("character motion",[x["topic"] for x in d["what_to_make"]])
        self.assertTrue(all(len(x["videos"])>=2 for x in d["what_to_make"]))
    def test_visibility_review_only(self):
        x={s["video_id"]:s for s in self.run_example()["unlisted_review"]}
        self.assertEqual(set(x),{"quiet","limited"})
        self.assertEqual(x["quiet"]["current"],"public")
        self.assertEqual(x["limited"]["current"],"private")
        self.assertTrue(all(s["proposed"]=="unlisted" and "no change" in s["state"] for s in x.values()))
    def test_no_analytics_mutation(self):
        before=(self.cat.read_bytes(),self.ana.read_bytes())
        self.run_example()
        self.assertEqual(before,(self.cat.read_bytes(),self.ana.read_bytes()))
    def edit_rows(self,edit):
        with self.ana.open(newline="") as f: rows=list(csv.reader(f))
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"a.csv"
            with p.open("w",newline="") as f:csv.writer(f).writerows(edit(rows))
            return analyze(self.c,self.cat,p)
    def test_duplicate_rejected(self):
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            self.edit_rows(lambda rows: rows+[rows[1]])
    def test_bad_CTR_rejected(self):
        def edit(rows):rows[1][7]="101";return rows
        with self.assertRaisesRegex(ValueError,"Invalid ctr"):
            self.edit_rows(edit)
    def test_misaligned_window_rejected(self):
        def edit(rows):rows[1][3]="2026-10-29";return rows
        with self.assertRaisesRegex(ValueError,"misaligned"):
            self.edit_rows(edit)
    def test_too_new_video_excluded_and_run_continues(self):
        with tempfile.TemporaryDirectory() as t:
            cat,ana=Path(t)/"c.csv",Path(t)/"a.csv"
            cat.write_text("channel_id,video_id,title,visibility,format,published_on,topic,visibility_reason,replacement_video_id\n"
                           "UCmock,valid,A mock video old enough,public,long,2026-09-01,,,\n"
                           "UCmock,fresh,A mock video too new,public,long,2026-11-20,,,\n",encoding="utf-8")
            ana.write_text("channel_id,video_id,window,window_end,source,views,impressions,ctr_pct,avg_view_pct,watch_minutes\n"
                           "UCmock,valid,trailing_28_days,2026-11-28,browse,400,5000,4,50,800\n"
                           "UCmock,fresh,trailing_28_days,2026-11-28,browse,300,4000,5,60,700\n",encoding="utf-8")
            r=analyze("UCmock",cat,ana)
        ex=r["coverage"]["excluded_window_too_short"]
        self.assertEqual([(x["video_id"],x["days_available"],x["days_required"]) for x in ex],[("fresh",9,28)])
        self.assertEqual([o["video_id"] for o in r["evidence"]],["valid"])
        self.assertEqual(r["coverage"]["public_without_analytics"],[])
        md=markdown(r)
        self.assertIn("## Excluded (window too short)",md)
        self.assertIn("9 of 28 days available",md)
    def test_no_exclusions_reported_as_none(self):
        r=self.run_example()
        self.assertEqual(r["coverage"]["excluded_window_too_short"],[])
        self.assertIn("## Excluded (window too short)\n\nNone.",markdown(r))
    def test_missing_ctr_and_tiny_peer_group(self):
        def edit(rows):rows[2][7]="";return rows
        r=self.edit_rows(edit)
        self.assertFalse(any(v["video_id"]=="package" and v["action"]=="test_packaging" for v in r["recommendations"]))
        self.assertFalse(analyze(self.c,self.cat,self.ana,min_peers=50)["recommendations"])
    def test_midrank_and_private_label(self):
        self.assertEqual(midrank(5,[1,5,5,9]),.5)
        self.assertIn("Private working report",markdown(self.run_example()))

if __name__=="__main__":unittest.main()

