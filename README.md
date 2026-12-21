# youtube-seo

A read-only channel review for deciding what to promote, what to test, which videos to make next, and which visibility changes deserve review. The channel is the scope, not a particular playlist. Nothing logs into YouTube, uploads, edits metadata, buys ads, or changes visibility.

## Run the synthetic example

Requires Python 3.10+, no dependencies.

```sh
python3 -m unittest -v
python3 youtube_seo.py --channel UC-fictional-channel --catalog examples/catalog.csv --analytics examples/analytics.csv --out example-output
```

The result is private Markdown and JSON. For an actual channel, start with its complete owner-authorized catalog and normalize verified YouTube Studio exports into the two formats below. The local prototype takes an exact channel ID or canonical `https://www.youtube.com/channel/UC…` URL and supplied files. A handle or handle URL works with a reviewed `--channel-map` JSON file (e.g. `{"@example":"UC-fictional-channel"}`). Automatic handle resolution, Studio/API acquisition and OAuth are not implemented yet. A public URL by itself does not supply private performance metrics. Split every analysis by channel; do not share owner analytics in the repository.

## Visualization mockups

Try the [four SVG studies and synthetic fixture](examples/visualization-mockups/README.md), or inspect the [editable Figma comparison](https://www.figma.com/design/BIviBC72NonSwplZHaxIEi?node-id=5-7). The designs cover channel-wide promotion, retention and packaging, topic opportunities, and unlisted review. They are design examples, not charts currently emitted by the CLI.

## Input contract

**Catalog CSV**: `channel_id,video_id,title,visibility,format,published_on,topic,visibility_reason,replacement_video_id`. One row per upload. Visibility is public, unlisted, or private; format is long, short, or live. Supply public dates in ISO format. Topic is an optional, reviewed editorial label; blank means unknown. Visibility reason is an editor note, not inferred from performance: superseded, duplicate, dated, off_topic, or limited_link_audience. Do not put credentials, raw comments, or personal information in either input.

**Analytics CSV**: `channel_id,video_id,window,window_end,source,views,impressions,ctr_pct,avg_view_pct,watch_minutes`. Use one aggregate per video/window/source. Accepted windows: first_7_days, first_28_days, first_90_days and corresponding trailing windows. ISO end dates are inclusive (first seven days end six calendar days after publication); the entire trailing window must fall on or after publication, and all rows within a trailing window use the same end date. Rows for videos too new to fill their window are skipped and listed under "Excluded (window too short)" instead of stopping the run; a `first_*` row with the wrong end date is still rejected. Use a single documented Studio reporting timezone. Sources: browse, suggested, search, shorts_feed, external, other. Keep blanks as missing. CTR is a percentage of registered YouTube thumbnail impressions for the same source, not all views; e.g. use 4.2 for 4.2%. Average view percentage can exceed 100 on replays; the normalizer must preserve that. Use the proper format-specific metric when combining sources is impossible, and abstain rather than guessing. API availability varies by report/dimension; retain a Studio export where a metric is unavailable through an API.

## How to read the report

- All public catalog uploads are accounted for, even if their analytics are missing. Unlisted and private rows are never growth candidates.
- Peer groups use the same format, traffic source and window; trailing comparisons also match broad age bands. By default, require at least five eligible *other* videos and 50 views for retention evidence. Packaging also requires 500 registered impressions and comparable CTR peers. These are configurable pilot heuristics, not statistically validated cutoffs.
- Strong retention and comparable reach nominate promotion. Strong retention plus weak CTR nominates a title/thumbnail test. Weak retention with reach flags a footage review, not a diagnosis. The Markdown shows one prioritized action per video; JSON preserves competing source-specific signals. The priority score combines relative retention and reach, not a promised lift.
- Topic briefs require repeat support across at least two distinct videos. They suggest a follow-up angle to validate with real search terms or viewer questions, not a generic trend scrape. This baseline does not yet use comments or query reports.
- Unlisted review is separate. A public video needs explicit editorial grounds; low views do not qualify. Private → unlisted comes up only when an editor marked a limited-link audience. Unlisted is not private: anyone with the link may be able to watch and share it. Check public playlists, active course resources, embeds and replacements before approving any change. This code has **no write path**.

## Reuse and next steps

This is original implementation, not a bundle of archived skills. The archive gives candidates, not permission to copy or execute. Reference patterns reviewed separately: [YouTube Packaging](https://github.com/flight505/skill-forge/tree/main/plugins/productivity/youtube-strategy/skills/yt-packaging), [YouTube SEO Generator](https://github.com/AlekseiUL/sprut-agent-kit/tree/main/skills/youtube-seo), [SEO Audit](https://github.com/coreyhaines31/marketingskills/tree/main/skills/seo-audit), and [Agentic Filmmaking](https://github.com/nikbearbrown/agentic-filmmaking). Pin versions and verify licenses before incorporating source code or text.

Next: channel URL/handle → confirmed channel ID and authorized Studio normalized export; benchmark on synthetic and one authorized real channel; add source reports, charts and an experiment ledger before considering an approval-gated workflow. See [Claude Code review prompt](CLAUDE-REVIEW-PROMPT.md).

Official sources: [channel reports](https://developers.google.com/youtube/analytics/channel_reports), [Studio title/thumbnail experiments](https://support.google.com/youtube/answer/16391400), [key moments for audience retention](https://support.google.com/youtube/answer/9314415), and [visibility](https://support.google.com/youtube/answer/157177).

