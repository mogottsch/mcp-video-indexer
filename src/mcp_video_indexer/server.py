import base64
import functools
import os
from contextlib import asynccontextmanager
from typing import AsyncIterator

from mcp.server.fastmcp import FastMCP

from mcp_video_indexer.client import VideoIndexerClient
from mcp_video_indexer.models import (
    DEFAULT_API_VERSION,
    ListVideosResult,
    SearchVideosResult,
    UploadVideoResult,
    VideoIndexerConfig,
    VideoInsights,
    VideoTimeline,
    VideoTranscript,
)
from mcp_video_indexer.postprocess import extract_insights, extract_timeline, extract_transcript


@asynccontextmanager
async def lifespan(_server: FastMCP) -> AsyncIterator[None]:
    yield
    if _get_client.cache_info().currsize > 0:
        await _get_client().close()


mcp = FastMCP("video-indexer", lifespan=lifespan)


@functools.cache
def _get_client() -> VideoIndexerClient:
    config = VideoIndexerConfig(
        subscription_id=os.environ["AZURE_SUBSCRIPTION_ID"],
        resource_group=os.environ["AZURE_RESOURCE_GROUP"],
        account_name=os.environ["VI_ACCOUNT_NAME"],
        account_id=os.environ["VI_ACCOUNT_ID"],
        location=os.environ["VI_LOCATION"],
        api_version=os.environ.get("VI_API_VERSION", DEFAULT_API_VERSION),
    )
    return VideoIndexerClient(config)


@mcp.tool()
async def upload_video(
    name: str,
    video_url: str | None = None,
    file_path: str | None = None,
    description: str | None = None,
    language: str = "auto",
    indexing_preset: str = "Default",
    privacy: str = "Private",
    callback_url: str | None = None,
) -> UploadVideoResult:
    """Upload a video to Azure Video Indexer for processing.

    Provide either a public URL or a local file path (not both).
    Returns the video ID for tracking indexing progress.

    Args:
        name: Display name for the video.
        video_url: Public URL to the video file.
        file_path: Local file path to upload (max 2GB).
        description: Optional description for the video.
        language: Source language code or 'auto' for detection.
        indexing_preset: Indexing preset: Default, AudioOnly, VideoOnly, AdvancedAudio, AdvancedVideo.
        privacy: Privacy mode: Private or Public.
        callback_url: Webhook URL called when indexing completes.
    """
    return await _get_client().upload_video(
        name=name,
        video_url=video_url,
        file_path=file_path,
        description=description,
        language=language,
        indexing_preset=indexing_preset,
        privacy=privacy,
        callback_url=callback_url,
    )


@mcp.tool()
async def get_video_index(
    video_id: str,
    include_summarized_insights: bool = True,
    language: str | None = None,
) -> dict:
    """Get the full raw Video Indexer JSON for a video.

    Warning: response can be very large (1MB+). Prefer get_video_insights,
    get_video_transcript, or get_video_timeline for structured access.

    Args:
        video_id: Video ID returned from upload or list.
        include_summarized_insights: Include the summarizedInsights section.
        language: Language code for translated insights.
    """
    return await _get_client().get_video_index(
        video_id=video_id,
        include_summarized_insights=include_summarized_insights,
        language=language,
    )


@mcp.tool()
async def get_video_insights(
    video_id: str,
    language: str | None = None,
) -> VideoInsights:
    """Get a compact summary of video insights: topics, keywords, brands, named people/locations,
    sentiments, emotions, speaker stats, and labels.

    Args:
        video_id: Video ID returned from upload or list.
        language: Language code for translated insights.
    """
    raw = await _get_client().get_video_index(
        video_id=video_id,
        include_summarized_insights=False,
        language=language,
    )
    return extract_insights(raw)


@mcp.tool()
async def get_video_transcript(
    video_id: str,
    language: str | None = None,
) -> VideoTranscript:
    """Get the full transcript of a video with speaker identification and timestamps per utterance.

    Args:
        video_id: Video ID returned from upload or list.
        language: Language code for translated transcript.
    """
    raw = await _get_client().get_video_index(
        video_id=video_id,
        include_summarized_insights=False,
        language=language,
    )
    return extract_transcript(raw)


@mcp.tool()
async def get_video_timeline(
    video_id: str,
    language: str | None = None,
) -> VideoTimeline:
    """Get the visual timeline of a video: scenes broken into shots with keyframe thumbnail IDs.
    Use get_video_thumbnail to retrieve keyframe images.

    Args:
        video_id: Video ID returned from upload or list.
        language: Language code for translated insights.
    """
    raw = await _get_client().get_video_index(
        video_id=video_id,
        include_summarized_insights=False,
        language=language,
    )
    return extract_timeline(raw)


@mcp.tool()
async def list_videos(
    page_size: int = 25,
    skip: int = 0,
    search_query: str | None = None,
) -> ListVideosResult:
    """List videos in the Video Indexer account with pagination.
    Returns video IDs, names, states, and processing progress.

    Args:
        page_size: Number of results per page (1-128).
        skip: Number of results to skip for pagination.
        search_query: Filter videos by name.
    """
    return await _get_client().list_videos(
        page_size=page_size,
        skip=skip,
        search_query=search_query,
    )


@mcp.tool()
async def get_video_captions(
    video_id: str,
    format: str = "Vtt",
    language: str | None = None,
) -> str:
    """Get video captions/subtitles in VTT, SRT, or other formats. Returns the caption file content as text.

    Args:
        video_id: Video ID returned from upload or list.
        format: Caption format: Vtt, Srt, Txt, Csv, JsonResult, Sami, Ttml.
        language: Language code for translated captions.
    """
    return await _get_client().get_video_captions(
        video_id=video_id,
        format=format,
        language=language,
    )


@mcp.tool()
async def search_videos(
    query: str,
    page_size: int = 25,
    skip: int = 0,
    search_in: str | None = None,
) -> SearchVideosResult:
    """Search across all indexed videos by transcript text, OCR, keywords, topics, or other content.
    Returns matching videos with search hit details.

    Args:
        query: Search query to find across all indexed videos.
        page_size: Number of results per page (1-128).
        skip: Number of results to skip for pagination.
        search_in: Restrict search scope, e.g. 'Transcript', 'Ocr', 'Keywords'.
    """
    return await _get_client().search_videos(
        query=query,
        page_size=page_size,
        skip=skip,
        search_in=search_in,
    )


@mcp.tool()
async def get_video_thumbnail(video_id: str, thumbnail_id: str) -> str:
    """Get a video thumbnail or keyframe image as base64-encoded PNG.
    Use thumbnail IDs from get_video_timeline or get_video_index.

    Args:
        video_id: Video ID returned from upload or list.
        thumbnail_id: Thumbnail ID from timeline keyframes or video index.
    """
    data = await _get_client().get_video_thumbnail(
        video_id=video_id,
        thumbnail_id=thumbnail_id,
    )
    return base64.b64encode(data).decode()


def main() -> None:
    transport = os.environ.get("MCP_TRANSPORT", "stdio")
    assert transport in ("stdio", "sse", "streamable-http")
    mcp.run(transport=transport)  # type: ignore[arg-type]


if __name__ == "__main__":
    main()
