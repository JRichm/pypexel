import os
import tempfile
import requests
from dotenv import load_dotenv
from pathlib import Path
from urllib.parse import urljoin
from typing import Optional, Dict, Any, Union

from .models import Photo, Video, VideoFile, Collection
from .utils import (
    parse_photo,
    parse_video,
    parse_collection
)


PathLike = Union[str, os.PathLike]

PHOTO_SIZES = ("original", "large2x", "large", "medium", "small", "portrait", "landscape", "tiny")

# (connect, read) timeouts in seconds. The read timeout applies between chunks, so large
# downloads are fine as long as data keeps arriving.
DOWNLOAD_TIMEOUT = (10, 60)
DOWNLOAD_CHUNK_SIZE = 1024 * 1024


class PexelsAPIError(Exception):
    """Custom exception for Pexels API errors"""
    pass


class Pexels:
    """A Python wrapper for the Pexels API to easily search and download photos and videos."""

    BASE_URL = "https://api.pexels.com/v1/"
    VIDEO_BASE_URL = "https://api.pexels.com/videos/"

    def __init__(self, api_key: Optional[str] = None):
        if api_key is None:
            # Only look in a .env file when no key was passed, so an explicit key has no
            # side effects on the process environment.
            load_dotenv()
        self.api_key = api_key or os.getenv("PEXELS_API_KEY")
        if not self.api_key:
            raise ValueError("API key is required. Provide it directly or set PEXELS_API_KEY environment variable.")

        self.headers = {
            "Authorization": self.api_key,
            "User-Agent": "pypexel/0.2.0"
        }


    def _make_request(self, endpoint: str, params: Optional[Dict[str, Any]] = None, base_url: Optional[str] = None) -> Dict[str, Any]:
        """Make a requset to the Pexels API.

        Args:
            endpoint (str): The API endpoint
            params (Optional[Dict[str, Any]], optional): Query parameters
            base_url (Optional[str], optional): Base URL to use. Defaults to BASE_URL

        Returns:
            Dict[str, Any]: JSON response from the API

        Raises:
            PexelsAPIError: If the API request fails
        """
        url = urljoin(base_url or self.BASE_URL, endpoint.lstrip('/'))

        # remove `None` values from params
        if params:
            params = { k: v for k, v in params.items() if v is not None }

        try:
            response = requests.get(url, headers=self.headers, params=params, timeout=30)
            response.raise_for_status()
            return response.json()

        except requests.exceptions.HTTPError as e:
            if response.status_code == 429:
                raise PexelsAPIError("API rate limit exceeded. Please wait before making more requests.")
            elif response.status_code == 403:
                raise PexelsAPIError("Invalid API key or insufficient permissions.")
            else:
                raise PexelsAPIError(f"HTTP error {response.status_code}: {response.text}")
        except requests.exceptions.RequestException as e:
            raise PexelsAPIError(f"Request failed: {str(e)}")
        except ValueError as e:
            raise PexelsAPIError(f"Invalid JSON response: {str(e)}")


    def search_photos(
            self,
            query: str,
            orientation: str = None,
            size: str = None,
            color: str = None,
            locale: str = None,
            page: Optional[int] = 1,
            per_page: Optional[int] = 15,
            as_objects: Optional[bool] = False
        ) -> dict:
        """Search for photos on Pexels

        Args:
            query (str): The search query (e.g., `Ocean`, `Tigers`, `People`)
            orientation (str, optional): Desired photo orientation: `landscape`, `portrait`, or `square`
            size (str, optional): Minimum photo size: `large` (24MP), `medium` (12MP), or `small` (4MP)
            color (str, optional): Desired photo color: `red`, `orange`, `yellow`, `green`, `turquoise`, `blue`, `violet`, `pink`, `brown`, `black`, `gray`, `white`, or hex code
            locale (str, optional): Search locale (e.g., `en-US`, `pt-BR`)
            page (int, optional): Page number (default: `1`)
            per_page (int, optional): Results per page, max `80` (default: `15`)
            as_objects (bool, optional): Return Photo objects instead of raw dict (default: `False`)

        Returns:
            dict: API response containing photos and metadata

        Raises:
            PexelsAPIError: If the API request fails
            ValueError: If parameters are invalid
        """

        if not query:
            raise ValueError("Query parameter is required")
        
        if per_page > 80:
            raise ValueError("per_page cannot exceed 80")
        
        if page < 1:
            raise ValueError("page must be >= 1")

        params = {
            "query": query,
            "orientation": orientation,
            "size": size,
            "color": color,
            "locale": locale,
            "page": page,
            "per_page": per_page,
        }
        
        response = self._make_request("search", params)

        if as_objects:
            return [parse_photo(photo) for photo in response.get('photos', [])]

        return response

    def search_videos(
        self,
        query: str,
        orientation: Optional[str] = None,
        size: Optional[str] = None,
        locale: Optional[str] = None,
        page: Optional[int] = 1,
        per_page: Optional[int] = 15,
        as_objects: Optional[bool] = False
    ) -> Dict[str, Any]:
        """Search for videos on Pexels

        Args:
            query (str): The search query (e.g., `Ocean`, `Tigers`, `People`)
            orientation (str, optional): Desired photo orientation: `landscape`, `portrait`, or `square`
            size (str, optional): Minimum photo size: `large` (4K), `medium` (Full HD), or `small` (HD)
            locale (str, optional): Search locale (e.g., `en-US`, `pt-BR`)
            page (int, optional): Page number (default: `1`)
            per_page (int, optional): Results per page, max `80` (default: `15`)
            as_objects (bool, optional): Return Video objects instead of raw dict (default: `False`)

        Returns:
            dict: API response containing videos and metadata

        Raises:
            PexelsAPIError: If the API request fails
            ValueError: If parameters are invalid
        """
        if not query:
            raise ValueError("Query parameter is required")
        
        if per_page > 80:
            raise ValueError("per_page cannot exceed 80")
        
        if page < 1:
            raise ValueError("page must be >= 1")

        params = {
            "query": query,
            "orientation": orientation,
            "size": size,
            "locale": locale,
            "page": page,
            "per_page": per_page,
        }

        response = self._make_request("search", params, self.VIDEO_BASE_URL)

        if as_objects:
            return [parse_video(video) for video in response.get('videos', [])]
        
        return response


    def get_photo(self, photo_id: Union[int, str], as_object: Optional[bool] = False) -> Dict[str, Any]:
        """Get a specific photo by ID.

        Args:
            photo_id (int or str): The photo ID
            as_object (bool, optional): Return Photo object instead of raw dict (default: `False`)

        Returns:
            dict: Photo data

        Raises:
            PexelsAPIError: If the API request fails
            ValueError: If parameters are invalid
        """

        response = self._make_request(f"photos/{photo_id}")
    
        if as_object:
            return parse_photo(response)
        
        return response


    def get_video(self, video_id: Union[int, str], as_object: Optional[bool] = False) -> Dict[str, Any]:
        """Get a specific video by ID.

        Args:
            video_id (int or str): The video ID
            as_object (bool, optional): Return Video object instead of raw dict (default: `False`)

        Returns:
            dict: Video data

        Raises:
            PexelsAPIError: If the API request fails
            ValueError: If parameters are invalid
        """

        response = self._make_request(f"videos/{video_id}", base_url=self.VIDEO_BASE_URL)
    
        if as_object:
            return parse_video(response)
        
        return response
    

    def get_curated_photos(
        self,
        page: Optional[int] = 1,
        per_page: Optional[int] = 15,
        as_objects: Optional[bool] = False
    ) -> Dict[str, Any]:
        """Get photos curated by the Pexels team.
        
        Args:
            page (int, optional): Page number (default: `1`)
            per_page (int, optional): Results per page, max `80` (default: `15`)
            as_objects (bool, optional): Return Photo objects instead of raw dict (default: `False`)

        Returns:
            dict: API response containing videos and metadata

        Raises:
            PexelsAPIError: If the API request fails
            ValueError: If parameters are invalid
        """
        
        if per_page > 80:
            raise ValueError("per_page cannot exceed 80")
        
        if page < 1:
            raise ValueError("page must be >= 1")
        
        params = {
            "page": page,
            "per_page": per_page,
        }

        response = self._make_request("curated", params)
    
        if as_objects:
            return [parse_photo(photo) for photo in response.get('photos', [])]

        return response
    

    def get_popular_videos(
        self,
        min_width: Optional[int] = None,
        min_height: Optional[int] = None,
        min_duration: Optional[int] = None,
        max_duration: Optional[int] = None,
        page: Optional[int] = 1,
        per_page: Optional[int] = 15,
        as_objects: Optional[bool] = False
    ) -> Dict[str, Any]:
        """Get the current popular Pexels videos.

        Args:
            min_width (_type_): The minimum width in pixels of the returned videos.
            min_height (_type_): The minimum height in pixels of the returned videos.
            min_duration (_type_): The minimum duration in seconds of the returned videos.
            max_duration (_type_): The maximum duration in seconds of the returned videos.
            page (int, optional): Page number (default: `1`)
            per_page (int, optional): Results per page, max `80` (default: `15`)
            as_objects (bool, optional): Return Video objects instead of raw dict (default: `False`)

        Returns:
            dict: API response containing videos and metadata

        Raises:
            PexelsAPIError: If the API request fails
            ValueError: If parameters are invalid
        """
        
        if per_page > 80:
            raise ValueError("per_page cannot exceed 80")
        
        if page < 1:
            raise ValueError("page must be >= 1")
        
        params = {
            "min_width": min_width,
            "min_height": min_height,
            "min_duration": min_duration,
            "max_duration": max_duration,
            "page": page,
            "per_page": per_page,
        }

        response = self._make_request("popular", params, base_url=self.VIDEO_BASE_URL)
    
        if as_objects:
            return [parse_video(video) for video in response.get('videos', [])]
        
        return response


    def get_featured_collections(
        self,
        page: Optional[int] = 1,
        per_page: Optional[int] = 15,
        as_objects: Optional[bool] = False
    ) -> Dict[str, Any]:
        """Get all featured collections on Pexels

        Args:
            page (int, optional): Page number (default: `1`)
            per_page (int, optional): Results per page, max `80` (default: `15`)
            as_objects (bool, optional): Return Collection objects instead of raw dict (default: `False`)

        Returns:
            dict: API response containing videos and metadata

        Raises:
            PexelsAPIError: If the API request fails
            ValueError: If parameters are invalid
        """        
        
        if per_page > 80:
            raise ValueError("per_page cannot exceed 80")
        
        if page < 1:
            raise ValueError("page must be >= 1")
        
        params = {
            "page": page,
            "per_page": per_page,
        }

        response = self._make_request("collections/featured", params)

        if as_objects:
            return [parse_collection(collection) for collection in response.get('collections', [])]
        
        return response
    
    
    def get_my_collections(
        self,
        page: Optional[int] = 1,
        per_page: Optional[int] = 15,
        as_objects: Optional[bool] = False
    ) -> Dict[str, Any]:
        """Get all of your collections.

        Args:
            page (int, optional): Page number (default: `1`)
            per_page (int, optional): Results per page, max `80` (default: `15`)
            as_objects (bool, optional): Return Collection objects instead of raw dict (default: `False`)

        Returns:
            dict: API response containing videos and metadata

        Raises:
            PexelsAPIError: If the API request fails
            ValueError: If parameters are invalid
        """
        
        if per_page > 80:
            raise ValueError("per_page cannot exceed 80")
        
        if page < 1:
            raise ValueError("page must be >= 1")
        
        params = {
            "page": page,
            "per_page": per_page,
        }

        resposne = self._make_request("collections", params)
    
        if as_objects:
            return [parse_collection(collection) for collection in resposne.get('collections', [])]
        
        return resposne


    def get_collection_media(
        self,
        collection_id: Union[int, str],
        media_type: Optional[str] = None,
        sort: Optional[str] = "asc",
        page: Optional[int] = 1,
        per_page: Optional[int] = 15,
        as_objects: Optional[bool] = False
    ) -> Dict[str, Any]:
        """Get all media within a collection

        Args:
            collection_id (int or str): ID of the Collection
            media_type (str, optional): The type of media you are requesting: `photos` or `videos`. If not given, all media will be returned.
            sort (str, optional): The order of items in the media collection: `asc` or `desc`
            page (int, optional): Page number (default: `1`)
            per_page (int, optional): Results per page, max `80` (default: `15`)
            as_objects (bool, optional): Return Photo/Video objects instead of raw dict (default: `False`)

        Returns:
            dict: API response containing videos and metadata

        Raises:
            PexelsAPIError: If the API request fails
            ValueError: If parameters are invalid
        """        

        if per_page > 80:
            raise ValueError("per_page cannot exceed 80")
        
        if page < 1:
            raise ValueError("page must be >= 1")
        
        if media_type not in ['photos', 'videos', None]:
            raise ValueError("media_type must be either `photos` or `videos`")
        
        params = {
            "type": media_type,
            "sort": sort,
            "page": page,
            "per_page": per_page,
        }

        response = self._make_request(f"collections/{collection_id}", params)

        if as_objects:
            videos = [parse_video(video) for video in [m for m in response.get('media', []) if m.get('type', '') == 'Video']]
            pictures = [parse_photo(photo) for photo in [m for m in response.get('media', []) if m.get('type', '') == 'Photo']]
            return videos + pictures
        
        return response
    

    def download_video(self, video: Video, quality: str, destination: Optional[PathLike] = None) -> Path:
        """Download the widest file of the requested quality for a video.

        Args:
            video (Video): Video object to download
            quality (str): Requested quality: `sd`, `hd`, `uhd`
            destination (str or PathLike, optional): File path to write, or an existing
                directory to write `<id>_<quality>.mp4` into. Default: the current directory.

        Returns:
            Path: The path of the downloaded video

        Raises:
            ValueError: If the quality is not available for this video
            PexelsAPIError: If the download fails (no partial file is left behind)
        """
        available_qualities = {v.quality for v in video.video_files}
        if quality not in available_qualities:
            raise ValueError(f"`{quality}` is not an available quality. Available: {available_qualities}")

        quality_videos = [v for v in video.video_files if v.quality == quality]
        quality_videos.sort(key=lambda v: v.width, reverse=True)
        selected = quality_videos[0]

        default_name = f"{video.id}_{quality}{_video_extension(selected)}"
        return self.download_video_file(selected, _resolve_destination(destination, default_name))

    def download_video_file(self, video_file: VideoFile, destination: PathLike) -> Path:
        """Download one specific file of a video (choose it from `video.video_files`).

        Use this when you need control over which rendition is downloaded, e.g. the one
        closest to a target resolution.

        Args:
            video_file (VideoFile): The rendition to download
            destination (str or PathLike): File path to write

        Returns:
            Path: The path of the downloaded file

        Raises:
            PexelsAPIError: If the download fails (no partial file is left behind)
        """
        if not video_file.link:
            raise PexelsAPIError(f"Video file {video_file.id} has no download link")
        return _download(video_file.link, Path(destination), self.headers["User-Agent"])

    def download_photo(self, photo: Photo, size: str = "original", destination: Optional[PathLike] = None) -> Path:
        """Download a photo in one of the sizes Pexels provides.

        Args:
            photo (Photo): Photo object to download
            size (str, optional): One of `original`, `large2x`, `large`, `medium`, `small`,
                `portrait`, `landscape`, `tiny` (default: `original`)
            destination (str or PathLike, optional): File path to write, or an existing
                directory to write `<id>_<size>.<ext>` into. Default: the current directory.

        Returns:
            Path: The path of the downloaded photo

        Raises:
            ValueError: If the size is unknown or not available for this photo
            PexelsAPIError: If the download fails (no partial file is left behind)
        """
        if size not in PHOTO_SIZES:
            raise ValueError(f"`{size}` is not a photo size. Available: {', '.join(PHOTO_SIZES)}")
        link = getattr(photo.src, size)
        if not link:
            raise ValueError(f"Photo {photo.id} has no `{size}` version")

        extension = Path(link.split("?", 1)[0]).suffix or ".jpg"
        default_name = f"{photo.id}_{size}{extension}"
        return _download(link, _resolve_destination(destination, default_name), self.headers["User-Agent"])


def _video_extension(video_file: VideoFile) -> str:
    """`video/mp4` -> `.mp4`; unknown types fall back to `.mp4`."""
    subtype = video_file.file_type.partition("/")[2]
    return f".{subtype}" if subtype.isalnum() else ".mp4"


def _resolve_destination(destination: Optional[PathLike], default_name: str) -> Path:
    if destination is None:
        return Path.cwd() / default_name
    path = Path(destination)
    return path / default_name if path.is_dir() else path


def _download(url: str, destination: Path, user_agent: str) -> Path:
    """Stream `url` to `destination` via a temporary file in the same directory, so a failed
    or interrupted download never leaves a partial file at `destination`."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=destination.parent, prefix=f".{destination.name}.", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as handle:
            # No Authorization header: media links are on Pexels' CDNs, not the API.
            with requests.get(url, stream=True, timeout=DOWNLOAD_TIMEOUT, headers={"User-Agent": user_agent}) as response:
                response.raise_for_status()
                for chunk in response.iter_content(chunk_size=DOWNLOAD_CHUNK_SIZE):
                    handle.write(chunk)
        os.replace(tmp_name, destination)
    except requests.exceptions.RequestException as e:
        Path(tmp_name).unlink(missing_ok=True)
        raise PexelsAPIError(f"Download failed: {e}") from e
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return destination