import time
from pathlib import Path

import httpx
from azure.identity.aio import DefaultAzureCredential

from mcp_video_indexer.models import (
    ListVideosResult,
    SearchResultVideo,
    SearchVideosResult,
    UploadVideoResult,
    VideoIndexerConfig,
    VideoSummary,
)

TOKEN_REFRESH_MARGIN_SECONDS = 300
ARM_SCOPE = "https://management.azure.com/.default"


class VideoIndexerClient:
    def __init__(self, config: VideoIndexerConfig) -> None:
        self._config = config
        self._credential = DefaultAzureCredential()
        self._http = httpx.AsyncClient(timeout=120)
        self._access_token: str | None = None
        self._token_expires_at: float = 0

    async def _get_arm_token(self) -> str:
        token = await self._credential.get_token(ARM_SCOPE)
        return token.token

    async def _ensure_access_token(self) -> str:
        if self._access_token and time.monotonic() < self._token_expires_at:
            return self._access_token

        arm_token = await self._get_arm_token()
        resp = await self._http.post(
            self._config.arm_token_url,
            headers={"Authorization": f"Bearer {arm_token}"},
            json={"permissionType": "Contributor", "scope": "Account"},
        )
        resp.raise_for_status()
        self._access_token = resp.json()["accessToken"]
        self._token_expires_at = time.monotonic() + 3600 - TOKEN_REFRESH_MARGIN_SECONDS
        return self._access_token  # type: ignore[return-value]

    async def _request(self, method: str, path: str, params: dict | None = None, **kwargs) -> httpx.Response:
        token = await self._ensure_access_token()
        url = f"{self._config.api_base}{path}"
        params = params or {}
        params["accessToken"] = token
        resp = await self._http.request(method, url, params=params, **kwargs)
        if resp.status_code == 401:
            self._access_token = None
            self._token_expires_at = 0
            token = await self._ensure_access_token()
            params["accessToken"] = token
            resp = await self._http.request(method, url, params=params, **kwargs)
        resp.raise_for_status()
        return resp

    async def upload_video(
        self,
        name: str,
        video_url: str | None = None,
        file_path: str | None = None,
        description: str | None = None,
        language: str = "auto",
        indexing_preset: str = "Default",
        privacy: str = "Private",
        callback_url: str | None = None,
    ) -> UploadVideoResult:
        if not video_url and not file_path:
            raise ValueError("Either video_url or file_path must be provided")
        if video_url and file_path:
            raise ValueError("Only one of video_url or file_path can be provided")

        params: dict = {
            "name": name,
            "language": language,
            "indexingPreset": indexing_preset,
            "privacy": privacy,
        }
        if video_url:
            params["videoUrl"] = video_url
        if description:
            params["description"] = description
        if callback_url:
            params["callbackUrl"] = callback_url

        if file_path:
            path = Path(file_path)
            if not path.exists():
                raise FileNotFoundError(f"File not found: {file_path}")
            file_content = path.read_bytes()
            resp = await self._request(
                "POST",
                "/Videos",
                params=params,
                files={"file": (path.name, file_content, "application/octet-stream")},
                timeout=httpx.Timeout(timeout=600.0),
            )
        else:
            resp = await self._request("POST", "/Videos", params=params)

        data = resp.json()
        return UploadVideoResult(
            id=data["id"],
            name=data["name"],
            state=data["state"],
            account_id=data.get("accountId"),
        )

    async def get_video_index(
        self,
        video_id: str,
        include_summarized_insights: bool = True,
        language: str | None = None,
    ) -> dict:
        params: dict = {"includeSummarizedInsights": str(include_summarized_insights).lower()}
        if language:
            params["language"] = language
        resp = await self._request("GET", f"/Videos/{video_id}/Index", params=params)
        return resp.json()

    async def list_videos(
        self,
        page_size: int = 25,
        skip: int = 0,
        search_query: str | None = None,
    ) -> ListVideosResult:
        params: dict = {"pageSize": page_size, "skip": skip}
        if search_query:
            params["query"] = search_query
        resp = await self._request("GET", "/Videos", params=params)
        data = resp.json()
        results = [
            VideoSummary(
                id=v["id"],
                name=v["name"],
                state=v["state"],
                duration_in_seconds=v.get("durationInSeconds"),
                processing_progress=v.get("processingProgress"),
                privacy=v.get("privacy"),
            )
            for v in data.get("results", [])
        ]
        return ListVideosResult(results=results, next_page=data.get("nextPage"))

    async def get_video_captions(
        self,
        video_id: str,
        format: str = "Vtt",
        language: str | None = None,
    ) -> str:
        params: dict = {"format": format}
        if language:
            params["language"] = language
        resp = await self._request("GET", f"/Videos/{video_id}/Captions", params=params)
        return resp.text

    async def search_videos(
        self,
        query: str,
        page_size: int = 25,
        skip: int = 0,
        search_in: str | None = None,
    ) -> SearchVideosResult:
        params: dict = {"query": query, "pageSize": page_size, "skip": skip}
        if search_in:
            params["textScope"] = search_in
        resp = await self._request("GET", "/Videos/Search", params=params)
        data = resp.json()
        results = [
            SearchResultVideo(
                id=v["id"],
                name=v["name"],
                state=v["state"],
                search_matches=v.get("searchMatches"),
            )
            for v in data.get("results", [])
        ]
        return SearchVideosResult(results=results, next_page=data.get("nextPage"))

    async def get_video_thumbnail(self, video_id: str, thumbnail_id: str) -> bytes:
        resp = await self._request("GET", f"/Videos/{video_id}/Thumbnails/{thumbnail_id}")
        return resp.content

    async def close(self) -> None:
        await self._http.aclose()
        await self._credential.close()
