import math
import os
from typing import Annotated

import requests
import typer

app = typer.Typer(
    help="A CLI tool to bulk-download Mapillary 360-degree panoramas within a specified radius.",
    add_completion=False
)

def get_bbox(lat: float, lon: float, radius_meters: int) -> str:
    """Calculates a bounding box around a center coordinate."""
    # 1 degree of latitude is roughly 111,111 meters
    lat_offset = radius_meters / 111111.0
    lon_offset = radius_meters / (111111.0 * math.cos(math.radians(lat)))
    
    min_lon = lon - lon_offset
    min_lat = lat - lat_offset
    max_lon = lon + lon_offset
    max_lat = lat + lat_offset
    
    return f"{min_lon},{min_lat},{max_lon},{max_lat}"

@app.command(context_settings={"ignore_unknown_options": True})
def fetch(
    lat: Annotated[float, typer.Argument(help="Latitude of the center point")],
    lon: Annotated[float, typer.Argument(help="Longitude of the center point")],
    token: Annotated[str, typer.Option(
        "--token", "-t",
        envvar="MAPILLARY_TOKEN",
        help="Mapillary API Client Token. Can also be set via MAPILLARY_TOKEN env var."
    )],
    radius: Annotated[int, typer.Option(
        "--radius", "-r",
        help="Radius around the center point in meters"
    )] = 100,
    output_dir: Annotated[str, typer.Option(
        "--output", "-o",
        help="Directory path to save the panoramas"
    )] = "mapillary_downloads"
):
    """
    Fetches 360-degree panoramas from Mapillary.
    """
    bbox = get_bbox(lat, lon, radius)
    url = f"https://graph.mapillary.com/images?bbox={bbox}&is_pano=true&fields=id,thumb_2048_url&limit=2000"
    
    headers = {'Authorization': f'OAuth {token}'}
    
    typer.secho(f"🔍 Searching for panoramas within {radius}m of ({lat}, {lon})...", fg=typer.colors.CYAN)
    response = requests.get(url, headers=headers)
    
    if response.status_code != 200:
        typer.secho(f"❌ Error fetching data from Mapillary: {response.text}", fg=typer.colors.RED)
        raise typer.Exit(code=1)
        
    data = response.json()
    images = data.get('data', [])
    
    if not images:
        typer.secho("⚠️ No 360-degree panoramas found in this bounding box.", fg=typer.colors.YELLOW)
        raise typer.Exit()
        
    typer.secho(f"✅ Found {len(images)} panoramas! Starting download...", fg=typer.colors.GREEN)
    os.makedirs(output_dir, exist_ok=True)
    
    with typer.progressbar(images, label="Downloading") as progress:
        for img in progress:
            img_id = img['id']
            img_url = img.get('thumb_2048_url') 
            
            if img_url:
                img_data = requests.get(img_url).content
                file_path = os.path.join(output_dir, f"{img_id}.jpg")
                with open(file_path, 'wb') as f:
                    f.write(img_data)
                    
    typer.secho(f"\n🎉 All downloads complete. Saved to './{output_dir}/'", fg=typer.colors.GREEN)

if __name__ == "__main__":
    app()
