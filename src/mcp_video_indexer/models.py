from pydantic import BaseModel, Field


DEFAULT_API_VERSION = "2024-01-01"


class VideoIndexerConfig(BaseModel):
    subscription_id: str
    resource_group: str
    account_name: str
    account_id: str
    location: str
    api_version: str = DEFAULT_API_VERSION

    @property
    def arm_token_url(self) -> str:
        return (
            f"https://management.azure.com/subscriptions/{self.subscription_id}"
            f"/resourceGroups/{self.resource_group}"
            f"/providers/Microsoft.VideoIndexer/accounts/{self.account_name}"
            f"/generateAccessToken?api-version={self.api_version}"
        )

    @property
    def api_base(self) -> str:
        return f"https://api.videoindexer.ai/{self.location}/Accounts/{self.account_id}"


class CamelModel(BaseModel):
    model_config = {"populate_by_name": True}


class UploadVideoResult(CamelModel):
    id: str
    name: str
    state: str
    account_id: str | None = Field(None, alias="accountId")


class VideoSummary(CamelModel):
    id: str
    name: str
    state: str
    duration_in_seconds: float | None = Field(None, alias="durationInSeconds")
    processing_progress: str | None = Field(None, alias="processingProgress")
    privacy: str | None = None


class ListVideosResult(CamelModel):
    results: list[VideoSummary]
    next_page: dict | None = Field(None, alias="nextPage")


class SearchResultVideo(CamelModel):
    id: str
    name: str
    state: str
    search_matches: list[dict] | None = Field(None, alias="searchMatches")


class SearchVideosResult(CamelModel):
    results: list[SearchResultVideo]
    next_page: dict | None = Field(None, alias="nextPage")


class TopicInsight(BaseModel):
    name: str
    confidence: float
    iptc_name: str | None = None
    iab_name: str | None = None


class KeywordInsight(BaseModel):
    name: str
    is_transcript: bool
    count: int


class BrandInsight(BaseModel):
    name: str
    confidence: float
    description: str | None = None


class NamedEntityInsight(BaseModel):
    name: str
    confidence: float
    description: str | None = None


class SentimentSummary(BaseModel):
    sentiment_type: str
    average_score: float
    count: int


class EmotionSummary(BaseModel):
    emotion_type: str
    count: int


class LabelInsight(BaseModel):
    name: str
    count: int


class SpeakerStats(BaseModel):
    id: int
    name: str
    talk_to_listen_ratio: float | None = None
    longest_monolog_seconds: int | None = None
    fragment_count: int | None = None
    word_count: int | None = None


class VideoInsights(BaseModel):
    video_id: str
    name: str
    state: str
    duration: str
    source_language: str
    topics: list[TopicInsight]
    keywords: list[KeywordInsight]
    brands: list[BrandInsight]
    named_people: list[NamedEntityInsight]
    named_locations: list[NamedEntityInsight]
    labels: list[LabelInsight]
    sentiments: list[SentimentSummary]
    emotions: list[EmotionSummary]
    speakers: list[SpeakerStats]
    moderation_banned_words: int


class TranscriptEntry(BaseModel):
    start: str
    end: str
    speaker_id: int
    speaker_name: str | None = None
    text: str
    confidence: float


class VideoTranscript(BaseModel):
    video_id: str
    name: str
    duration: str
    source_language: str
    speakers: list[SpeakerStats]
    entries: list[TranscriptEntry]


class TimelineShot(BaseModel):
    id: int
    start: str
    end: str
    keyframe_thumbnail_ids: list[str]


class TimelineScene(BaseModel):
    id: int
    start: str
    end: str
    shots: list[TimelineShot]


class VideoTimeline(BaseModel):
    video_id: str
    name: str
    duration: str
    scenes: list[TimelineScene]
