from mcp_video_indexer.models import (
    BrandInsight,
    EmotionSummary,
    KeywordInsight,
    LabelInsight,
    NamedEntityInsight,
    SentimentSummary,
    SpeakerStats,
    TimelineScene,
    TimelineShot,
    TopicInsight,
    TranscriptEntry,
    VideoInsights,
    VideoTimeline,
    VideoTranscript,
)


def _get_video_meta(raw: dict) -> tuple[dict, dict]:
    video = raw["videos"][0]
    insights = video["insights"]
    return video, insights


def _build_speaker_stats(insights: dict) -> list[SpeakerStats]:
    stats = insights.get("statistics", {})
    talk_ratios = stats.get("speakerTalkToListenRatio", {})
    longest_mono = stats.get("speakerLongestMonolog", {})
    frag_counts = stats.get("speakerNumberOfFragments", {})
    word_counts = stats.get("speakerWordCount", {})

    return [
        SpeakerStats(
            id=s["id"],
            name=s["name"],
            talk_to_listen_ratio=talk_ratios.get(str(s["id"])),
            longest_monolog_seconds=longest_mono.get(str(s["id"])),
            fragment_count=frag_counts.get(str(s["id"])),
            word_count=word_counts.get(str(s["id"])),
        )
        for s in insights.get("speakers", [])
    ]


def extract_insights(raw: dict) -> VideoInsights:
    video, insights = _get_video_meta(raw)

    topics = [
        TopicInsight(
            name=t["name"],
            confidence=t["confidence"],
            iptc_name=t.get("iptcName"),
            iab_name=t.get("iabName"),
        )
        for t in insights.get("topics", [])
    ]

    keywords = [
        KeywordInsight(
            name=k["text"],
            is_transcript=k.get("isTranscript", False),
            count=len(k.get("instances", [])),
        )
        for k in insights.get("keywords", [])
    ]

    brands = [
        BrandInsight(
            name=b["name"],
            confidence=b["confidence"],
            description=b.get("description"),
        )
        for b in insights.get("brands", [])
    ]

    named_people = [
        NamedEntityInsight(
            name=p["name"],
            confidence=p["confidence"],
            description=p.get("description"),
        )
        for p in insights.get("namedPeople", [])
    ]

    named_locations = [
        NamedEntityInsight(
            name=loc["name"],
            confidence=loc["confidence"],
            description=loc.get("description"),
        )
        for loc in insights.get("namedLocations", [])
    ]

    labels = [
        LabelInsight(name=label["name"], count=len(label.get("instances", []))) for label in insights.get("labels", [])
    ]

    sentiments = [
        SentimentSummary(
            sentiment_type=s["sentimentType"],
            average_score=s["averageScore"],
            count=len(s.get("instances", [])),
        )
        for s in insights.get("sentiments", [])
    ]

    emotions = [
        EmotionSummary(
            emotion_type=e["type"],
            count=len(e.get("instances", [])),
        )
        for e in insights.get("emotions", [])
    ]

    moderation = insights.get("textualContentModeration", {})

    return VideoInsights(
        video_id=raw["id"],
        name=raw["name"],
        state=raw["state"],
        duration=insights.get("duration", raw.get("duration", "")),
        source_language=insights.get("sourceLanguage", ""),
        topics=topics,
        keywords=keywords,
        brands=brands,
        named_people=named_people,
        named_locations=named_locations,
        labels=labels,
        sentiments=sentiments,
        emotions=emotions,
        speakers=_build_speaker_stats(insights),
        moderation_banned_words=moderation.get("bannedWordsCount", 0),
    )


def extract_transcript(raw: dict) -> VideoTranscript:
    video, insights = _get_video_meta(raw)

    speaker_map: dict[int, str] = {s["id"]: s["name"] for s in insights.get("speakers", [])}

    entries = []
    for t in insights.get("transcript", []):
        instance = t["instances"][0]
        entries.append(
            TranscriptEntry(
                start=instance["start"],
                end=instance["end"],
                speaker_id=t["speakerId"],
                speaker_name=speaker_map.get(t["speakerId"]),
                text=t["text"],
                confidence=t["confidence"],
            )
        )

    return VideoTranscript(
        video_id=raw["id"],
        name=raw["name"],
        duration=insights.get("duration", raw.get("duration", "")),
        source_language=insights.get("sourceLanguage", ""),
        speakers=_build_speaker_stats(insights),
        entries=entries,
    )


def extract_timeline(raw: dict) -> VideoTimeline:
    video, insights = _get_video_meta(raw)

    shots_by_time = []
    for s in insights.get("shots", []):
        inst = s["instances"][0]
        keyframe_ids = [kf["instances"][0]["thumbnailId"] for kf in s.get("keyFrames", []) if kf.get("instances")]
        shots_by_time.append(
            (
                inst["start"],
                inst["end"],
                TimelineShot(
                    id=s["id"],
                    start=inst["start"],
                    end=inst["end"],
                    keyframe_thumbnail_ids=keyframe_ids,
                ),
            )
        )

    scenes = []
    for scene in insights.get("scenes", []):
        scene_inst = scene["instances"][0]
        scene_start = scene_inst["start"]
        scene_end = scene_inst["end"]

        matched_shots = [
            shot for s_start, s_end, shot in shots_by_time if s_start >= scene_start and s_end <= scene_end
        ]

        scenes.append(
            TimelineScene(
                id=scene["id"],
                start=scene_start,
                end=scene_end,
                shots=matched_shots,
            )
        )

    return VideoTimeline(
        video_id=raw["id"],
        name=raw["name"],
        duration=insights.get("duration", raw.get("duration", "")),
        scenes=scenes,
    )
