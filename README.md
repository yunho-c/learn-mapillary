# Mapillary Panorama Downloads

This repo contains a small downloader for Mapillary 360-degree panoramas. It is intended to produce image folders that can be used by PFGS360's `streetview-dataparser`.

## Setup

Put a Mapillary access token in `.envrc`:

```bash
export MAPILLARY_TOKEN=...
```

Load it before running the downloader:

```bash
source .envrc
```

## Download Ordered Panoramas

For the Vive Luxe test area:

```bash
python download_pano_from_area.py 32.82829196102635 -117.14082493334622 \
  --radius 100 \
  --output vive_luxe_data_ordered \
  --sort gps
```

The downloader writes:

- `{image_id}.jpg` for each panorama.
- `metadata.csv` for tools that need ordered frames.
- `metadata.json` with the same manifest content.

The CSV includes `filename`, `sequence_index`, `id`, `captured_at`, `lat`, `lon`, compass fields, Mapillary sequence id, and the source image URL.

## PFGS360 Usage

Use the metadata manifest so frames are ordered by the downloader instead of lexicographic image id:

```bash
ns-train pfgs360 --experiment-name vive-luxe-ordered-full \
  streetview-dataparser \
  --data ~/GitHub/learn-mapillary/vive_luxe_data_ordered \
  --manifest metadata.csv \
  --eval-mode all \
  --scene-radius 10.0
```

`--eval-mode all` keeps the training sequence contiguous. This matters for PFGS360 because pose registration depends on adjacent frames having strong overlap.

## Ordering Modes

- `--sort gps`: nearest-neighbor ordering using GPS coordinates, starting from the query center. This is the default and is usually best for pose-free reconstruction.
- `--sort sequence`: order by Mapillary sequence id, then capture time.
- `--sort captured_at`: order by capture timestamp.
- `--sort api`: preserve Mapillary API response order.

The raw JPEGs do not carry EXIF metadata, so keep `metadata.csv` with the downloaded image directory.
