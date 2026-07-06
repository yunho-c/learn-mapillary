import requests
import math
import os

ACCESS_TOKEN = 'YOUR_MAPILLARY_CLIENT_TOKEN'

def get_bbox(lat, lon, radius_meters):
    # 1 degree of latitude is roughly 111,111 meters
    lat_offset = radius_meters / 111111.0
    lon_offset = radius_meters / (111111.0 * math.cos(math.radians(lat)))
    
    min_lon = lon - lon_offset
    min_lat = lat - lat_offset
    max_lon = lon + lon_offset
    max_lat = lat + lat_offset
    
    # Mapillary expects: min_lon, min_lat, max_lon, max_lat
    return f"{min_lon},{min_lat},{max_lon},{max_lat}"

def download_mapillary_panoramas(lat, lon, radius=100):
    bbox = get_bbox(lat, lon, radius)
    
    # Using is_pano=true ensures we only grab 360-degree spherical images
    # thumb_2048_url is widely accessible; thumb_original_url may require elevated API permissions
    url = f"https://graph.mapillary.com/images?bbox={bbox}&is_pano=true&fields=id,thumb_2048_url&limit=2000"
    
    headers = {'Authorization': f'OAuth {ACCESS_TOKEN}'}
    response = requests.get(url, headers=headers)
    data = response.json()
    
    if 'data' not in data:
        print("Error fetching data:", data)
        return
        
    images = data['data']
    print(f"Found {len(images)} panoramas within a {radius}m radius.")
    
    output_dir = 'mapillary_downloads'
    os.makedirs(output_dir, exist_ok=True)
    
    for img in images:
        img_id = img['id']
        img_url = img.get('thumb_2048_url') 
        
        if img_url:
            print(f"Downloading {img_id}.jpg...")
            img_data = requests.get(img_url).content
            with open(os.path.join(output_dir, f"{img_id}.jpg"), 'wb') as f:
                f.write(img_data)

# Example: 100m radius around Balboa Park
download_mapillary_panoramas(lat=32.7341, lon=-117.1445, radius=100)
