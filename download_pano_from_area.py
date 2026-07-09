import csv
import json
import math
import os
from pathlib import Path
from typing import Annotated, Any

import requests
import typer

app = typer.Typer(
    help="A CLI tool to bulk-download Mapillary 360-degree panoramas within a specified radius.",
    add_completion=False,
)

GRAPH_URL = "https://graph.mapillary.com/images"
REQUEST_TIMEOUT = 30
IMAGE_FIELDS = [
    "id",
    "thumb_2048_url",
    "captured_at",
    "geometry",
    "compass_angle",
    "computed_geometry",
    "computed_compass_angle",
    "sequence",
    "is_pano",
    "height",
    "width",
    "quality_score",
]
OPTIONAL_FIELDS = [
    "computed_geometry",
    "computed_compass_angle",
    "sequence",
    "quality_score",
]
CSV_FIELDS = [
    "filename",
    "sequence_index",
    "id",
    "captured_at",
    "lat",
    "lon",
    "compass_angle",
    "computed_compass_angle",
    "sequence",
    "is_pano",
    "width",
    "height",
    "quality_score",
    "thumb_2048_url",
]


def get_bbox(lat: float, lon: float, radius_meters: int) -> str:
    """Calculates a bounding box around a center coordinate."""
    lat_offset = radius_meters / 111111.0
    lon_offset = radius_meters / (111111.0 * math.cos(math.radians(lat)))

    min_lon = lon - lon_offset
    min_lat = lat - lat_offset
    max_lon = lon + lon_offset
    max_lat = lat + lat_offset

    return f"{min_lon},{min_lat},{max_lon},{max_lat}"


def haversine_meters(lat_a: float, lon_a: float, lat_b: float, lon_b: float) -> float:
    radius = 6371000.0
    phi_a = math.radians(lat_a)
    phi_b = math.radians(lat_b)
    d_phi = math.radians(lat_b - lat_a)
    d_lambda = math.radians(lon_b - lon_a)
    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi_a) * math.cos(phi_b) * math.sin(d_lambda / 2.0) ** 2
    return 2.0 * radius * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def point_from_geometry(geometry: dict[str, Any] | None) -> tuple[float | None, float | None]:
    if not geometry:
        return None, None
    coordinates = geometry.get("coordinates")
    if not isinstance(coordinates, list) or len(coordinates) < 2:
        return None, None
    return float(coordinates[1]), float(coordinates[0])


def extract_point(image: dict[str, Any]) -> tuple[float | None, float | None]:
    lat, lon = point_from_geometry(image.get("geometry"))
    if lat is not None and lon is not None:
        return lat, lon
    return point_from_geometry(image.get("computed_geometry"))


def normalized_row(image: dict[str, Any], sequence_index: int) -> dict[str, Any]:
    lat, lon = extract_point(image)
    image_id = image["id"]
    return {
        "filename": f"{image_id}.jpg",
        "sequence_index": sequence_index,
        "id": image_id,
        "captured_at": image.get("captured_at", ""),
        "lat": "" if lat is None else lat,
        "lon": "" if lon is None else lon,
        "compass_angle": image.get("compass_angle", ""),
        "computed_compass_angle": image.get("computed_compass_angle", ""),
        "sequence": image.get("sequence", ""),
        "is_pano": image.get("is_pano", ""),
        "width": image.get("width", ""),
        "height": image.get("height", ""),
        "quality_score": image.get("quality_score", ""),
        "thumb_2048_url": image.get("thumb_2048_url", ""),
    }


def sort_by_gps(images: list[dict[str, Any]], center_lat: float, center_lon: float) -> list[dict[str, Any]]:
    remaining = images[:]
    ordered = []

    def distance_to(lat: float, lon: float, image: dict[str, Any]) -> float:
        img_lat, img_lon = extract_point(image)
        if img_lat is None or img_lon is None:
            return float("inf")
        return haversine_meters(lat, lon, img_lat, img_lon)

    current_lat = center_lat
    current_lon = center_lon
    while remaining:
        next_image = min(remaining, key=lambda image: distance_to(current_lat, current_lon, image))
        remaining.remove(next_image)
        ordered.append(next_image)
        next_lat, next_lon = extract_point(next_image)
        if next_lat is not None and next_lon is not None:
            current_lat, current_lon = next_lat, next_lon

    return ordered


def sort_images(
    images: list[dict[str, Any]],
    center_lat: float,
    center_lon: float,
    sort_mode: str,
) -> list[dict[str, Any]]:
    if sort_mode not in ["sequence", "captured_at", "gps", "api"]:
        raise ValueError(f"Unknown sort mode {sort_mode}. Expected one of: sequence, captured_at, gps, api.")
    if sort_mode == "api":
        return images
    if sort_mode == "captured_at":
        return sorted(images, key=lambda image: (image.get("captured_at") is None, image.get("captured_at", ""), image["id"]))
    if sort_mode == "sequence":
        return sorted(
            images,
            key=lambda image: (
                image.get("sequence") in [None, ""],
                str(image.get("sequence", "")),
                image.get("captured_at") is None,
                image.get("captured_at", ""),
                image["id"],
            ),
        )
    return sort_by_gps(images, center_lat=center_lat, center_lon=center_lon)


def write_manifest(images: list[dict[str, Any]], output_dir: Path) -> None:
    rows = [normalized_row(image, sequence_index=index) for index, image in enumerate(images)]
    csv_path = output_dir / "metadata.csv"
    json_path = output_dir / "metadata.json"

    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    with open(json_path, "w") as f:
        json.dump({"images": rows}, f, indent=2)

    typer.secho(f"📝 Wrote metadata manifests: {csv_path} and {json_path}", fg=typer.colors.GREEN)


def request_json(url: str, headers: dict[str, str], params: dict[str, Any] | None = None) -> dict[str, Any]:
    response = requests.get(url, headers=headers, params=params, timeout=REQUEST_TIMEOUT)
    if response.status_code != 200:
        raise requests.HTTPError(response.text, response=response)
    return response.json()


def fetch_images_metadata(bbox: str, headers: dict[str, str]) -> list[dict[str, Any]]:
    fields = IMAGE_FIELDS[:]
    while True:
        try:
            return _fetch_images_metadata_with_fields(bbox=bbox, headers=headers, fields=fields)
        except requests.HTTPError as error:
            if error.response is None or error.response.status_code != 400:
                raise
            removed = False
            for field in OPTIONAL_FIELDS:
                if field in fields and field in error.response.text:
                    typer.secho(f"⚠️ Mapillary rejected field '{field}', retrying without it.", fg=typer.colors.YELLOW)
                    fields.remove(field)
                    removed = True
                    break
            if not removed:
                raise


def _fetch_images_metadata_with_fields(bbox: str, headers: dict[str, str], fields: list[str]) -> list[dict[str, Any]]:
    params = {
        "bbox": bbox,
        "is_pano": "true",
        "fields": ",".join(fields),
        "limit": 2000,
    }
    images: list[dict[str, Any]] = []
    url = GRAPH_URL

    while url:
        data = request_json(url, headers=headers, params=params if url == GRAPH_URL else None)
        images.extend(data.get("data", []))
        url = data.get("paging", {}).get("next")

    return images


@app.command(context_settings={"ignore_unknown_options": True})
def fetch(
    lat: Annotated[float, typer.Argument(help="Latitude of the center point")],
    lon: Annotated[float, typer.Argument(help="Longitude of the center point")],
    token: Annotated[
        str,
        typer.Option(
            "--token",
            "-t",
            envvar="MAPILLARY_TOKEN",
            help="Mapillary API Client Token. Can also be set via MAPILLARY_TOKEN env var.",
        ),
    ],
    radius: Annotated[int, typer.Option("--radius", "-r", help="Radius around the center point in meters")] = 100,
    output_dir: Annotated[
        str,
        typer.Option("--output", "-o", help="Directory path to save the panoramas"),
    ] = "mapillary_downloads",
    manifest: Annotated[bool, typer.Option("--manifest/--no-manifest", help="Write metadata.csv and metadata.json")] = True,
    overwrite: Annotated[bool, typer.Option("--overwrite/--skip-existing", help="Re-download existing image files")] = False,
    sort_mode: Annotated[str, typer.Option("--sort", help="Ordering to use: sequence, captured_at, gps, or api")] = "gps",
):
    """Fetches 360-degree panoramas from Mapillary."""
    bbox = get_bbox(lat, lon, radius)
    headers = {"Authorization": f"OAuth {token}"}
    output_path = Path(output_dir)

    typer.secho(f"🔍 Searching for panoramas within {radius}m of ({lat}, {lon})...", fg=typer.colors.CYAN)
    try:
        images = fetch_images_metadata(bbox=bbox, headers=headers)
    except requests.HTTPError as error:
        typer.secho(f"❌ Error fetching data from Mapillary: {error.response.text}", fg=typer.colors.RED)
        raise typer.Exit(code=1) from error

    if not images:
        typer.secho("⚠️ No 360-degree panoramas found in this bounding box.", fg=typer.colors.YELLOW)
        raise typer.Exit()

    images = sort_images(images, center_lat=lat, center_lon=lon, sort_mode=sort_mode)
    typer.secho(f"✅ Found {len(images)} panoramas. Starting download...", fg=typer.colors.GREEN)
    output_path.mkdir(parents=True, exist_ok=True)

    downloaded = 0
    skipped = 0
    with typer.progressbar(images, label="Downloading") as progress:
        for image in progress:
            image_id = image["id"]
            image_url = image.get("thumb_2048_url")
            if not image_url:
                continue

            file_path = output_path / f"{image_id}.jpg"
            if file_path.exists() and not overwrite:
                skipped += 1
                continue

            response = requests.get(image_url, timeout=REQUEST_TIMEOUT)
            response.raise_for_status()
            file_path.write_bytes(response.content)
            downloaded += 1

    if manifest:
        write_manifest(images, output_path)

    typer.secho(
        f"\n🎉 Complete. Downloaded {downloaded}, skipped {skipped}. Saved to '{output_path}'.",
        fg=typer.colors.GREEN,
    )


if __name__ == "__main__":
    app()
