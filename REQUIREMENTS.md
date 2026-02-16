# mcp-video-indexer

MCP server for Azure AI Video Indexer. Exposes upload, indexing, and insight retrieval as MCP tools.

## Stack

- Python 3.12+
- `mcp` SDK (`pip install mcp`) — use the `FastMCP` high-level server API
- `httpx` for async HTTP
- `azure-identity` for authentication via `DefaultAzureCredential`
- `pydantic` for structured data
- Transport: **stdio** (local MCP server)
- Package manager: **uv**

## Authentication

Azure AI Video Indexer uses a **two-step auth flow**:

1. **ARM token**: Obtain a bearer token via `DefaultAzureCredential` (supports managed identity, az cli, env vars, etc.).
2. **VI access token**: Call the ARM endpoint to generate a Video Indexer-scoped access token. This token is passed as a query parameter (`accessToken`) on all data-plane API calls.

### Generate Access Token (ARM)

```
POST https://management.azure.com/subscriptions/{subscriptionId}/resourceGroups/{resourceGroupName}/providers/Microsoft.VideoIndexer/accounts/{accountName}/generateAccessToken?api-version=2024-01-01

Headers:
  Authorization: Bearer <ARM token>

Body:
{
  "permissionType": "Contributor",
  "scope": "Account"
}

Response:
{
  "accessToken": "<VI access token>"
}
```

Access tokens **expire every hour**. The client must handle refresh transparently.

### Required Environment Variables

| Variable | Description |
|---|---|
| `AZURE_SUBSCRIPTION_ID` | Azure subscription ID |
| `AZURE_RESOURCE_GROUP` | Resource group containing the VI account |
| `VI_ACCOUNT_NAME` | Video Indexer account name |
| `VI_ACCOUNT_ID` | Video Indexer account ID (GUID, visible in portal overview) |
| `VI_LOCATION` | Azure region of the VI account (e.g. `westeurope`, `eastus`) |

Authentication to ARM is handled by `DefaultAzureCredential` (no extra env vars needed if `az login` is active or managed identity is configured).

## Data-Plane API Base URL

```
https://api.videoindexer.ai/{location}/Accounts/{accountId}
```

All data-plane calls pass `accessToken` as a query parameter.

## MCP Tools

### 1. `upload_video`

Upload a video from a URL and start indexing.

**Parameters:**

| Name | Type | Required | Description |
|---|---|---|---|
| `video_url` | string | yes | Publicly accessible URL (or SAS URL) of the video file |
| `name` | string | yes | Display name for the video |
| `description` | string | no | Optional description |
| `language` | string | no | Source language (e.g. `en-US`). Default: `auto` |
| `indexing_preset` | string | no | One of: `Default`, `AudioOnly`, `VideoOnly`, `BasicAudio`, `AdvancedAudio`, `AdvancedVideo`, `AdvancedVideoAndAudio`. Default: `Default` |
| `privacy` | string | no | `Private` or `Public`. Default: `Private` |
| `callback_url` | string | no | Webhook URL to call when indexing completes |

**API call:**

```
POST https://api.videoindexer.ai/{location}/Accounts/{accountId}/Videos
  ?accessToken={token}
  &name={name}
  &videoUrl={video_url}
  &description={description}
  &language={language}
  &indexingPreset={indexing_preset}
  &privacy={privacy}
  &callbackUrl={callback_url}
```

**Returns:** Video ID and initial processing state.

### 2. `get_video_index`

Get the full index (all insights) for a video.

**Parameters:**

| Name | Type | Required | Description |
|---|---|---|---|
| `video_id` | string | yes | The video ID returned from upload |
| `include_summarized_insights` | bool | no | Include summarized insights. Default: `true` |
| `language` | string | no | Language for translation of insights |

**API call:**

```
GET https://api.videoindexer.ai/{location}/Accounts/{accountId}/Videos/{videoId}/Index
  ?accessToken={token}
  &includeSummarizedInsights={include_summarized_insights}
  &language={language}
```

**Returns:** Full JSON with all insights — transcript, OCR, faces, topics, keywords, labels, sentiments, emotions, named entities, brands, audio effects, etc.

### 3. `list_videos`

List videos in the account.

**Parameters:**

| Name | Type | Required | Description |
|---|---|---|---|
| `page_size` | int | no | Number of results per page. Default: `25`, max: `200` |
| `skip` | int | no | Number of results to skip (pagination) |
| `search_query` | string | no | Free-text search filter |

**API call:**

```
GET https://api.videoindexer.ai/{location}/Accounts/{accountId}/Videos
  ?accessToken={token}
  &pageSize={page_size}
  &skip={skip}
```

**Returns:** List of videos with ID, name, state, duration, processing progress.

### 4. `get_video_captions`

Download captions/transcript in a specific format.

**Parameters:**

| Name | Type | Required | Description |
|---|---|---|---|
| `video_id` | string | yes | The video ID |
| `format` | string | no | `Vtt`, `Srt`, `Txt`, `Csv`. Default: `Vtt` |
| `language` | string | no | Language code for translated captions |

**API call:**

```
GET https://api.videoindexer.ai/{location}/Accounts/{accountId}/Videos/{videoId}/Captions
  ?accessToken={token}
  &format={format}
  &language={language}
```

**Returns:** Caption/transcript content as text.

### 5. `search_videos`

Search across all indexed videos by keywords, topics, or people.

**Parameters:**

| Name | Type | Required | Description |
|---|---|---|---|
| `query` | string | yes | Search query string |
| `page_size` | int | no | Results per page. Default: `25` |
| `skip` | int | no | Pagination offset |
| `search_in` | string | no | Comma-separated scopes: `Title`, `Description`, `Transcript`, `Ocr`, `Keywords`, `Topics`, `Faces`, `Labels`, `NamedLocations`, `NamedPeople`, `Brands` |

**API call:**

```
GET https://api.videoindexer.ai/{location}/Accounts/{accountId}/Videos/Search
  ?accessToken={token}
  &query={query}
  &pageSize={page_size}
  &skip={skip}
  &textScope={search_in}
```

**Returns:** Matching videos with search result highlights and timestamps.

### 6. `get_video_thumbnail`

Get a thumbnail image for a video or a specific face/frame.

**Parameters:**

| Name | Type | Required | Description |
|---|---|---|---|
| `video_id` | string | yes | The video ID |
| `thumbnail_id` | string | yes | Thumbnail ID from the video index |

**API call:**

```
GET https://api.videoindexer.ai/{location}/Accounts/{accountId}/Videos/{videoId}/Thumbnails/{thumbnailId}
  ?accessToken={token}
```

**Returns:** Binary image data (JPEG).

## Project Structure

```
mcp-video-indexer/
  pyproject.toml
  src/
    mcp_video_indexer/
      __init__.py
      server.py          # FastMCP server definition, tool registration
      client.py          # Video Indexer API client (httpx, auth, token refresh)
      models.py          # Pydantic models for API responses
  uv.lock
```

## OpenCode Integration

Add to `opencode.json`:

```json
{
  "mcp": {
    "video-indexer": {
      "type": "local",
      "command": ["uv", "run", "--directory", "/home/moritz/dev/mcp-video-indexer", "mcp-video-indexer"],
      "environment": {
        "AZURE_SUBSCRIPTION_ID": "{env:AZURE_SUBSCRIPTION_ID}",
        "AZURE_RESOURCE_GROUP": "{env:AZURE_RESOURCE_GROUP}",
        "VI_ACCOUNT_NAME": "{env:VI_ACCOUNT_NAME}",
        "VI_ACCOUNT_ID": "{env:VI_ACCOUNT_ID}",
        "VI_LOCATION": "{env:VI_LOCATION}"
      }
    }
  }
}
```

## Key Implementation Notes

- Access tokens expire hourly. Cache the token and refresh it proactively (e.g. after 55 minutes or on 401 response).
- `upload_video` is async on the API side — it returns immediately with a video ID while indexing happens in the background. The `get_video_index` tool should indicate processing state so the caller knows when insights are ready.
- The Video Indexer data-plane API does **not** use the standard `Authorization` header. Instead, the access token is passed as a `?accessToken=` query parameter on every request.
- Rate limits: 10 upload requests/sec, 120 uploads/min. Other API calls are not rate-limited by the service.
- Video file size limit: 30 GB, duration limit: 4 hours.
- No official Python SDK exists — all calls go through REST.

## References

- [API Developer Portal](https://api-portal.videoindexer.ai/)
- [API Quickstart](https://learn.microsoft.com/azure/azure-video-indexer/video-indexer-use-apis)
- [API Samples (GitHub)](https://github.com/Azure-Samples/azure-video-indexer-samples/tree/master/API-Samples)
- [Generate Access Token (ARM)](https://learn.microsoft.com/rest/api/videoindexer/stable/generate/access-token)
- [Insights Overview](https://learn.microsoft.com/azure/azure-video-indexer/insights-overview)
- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
