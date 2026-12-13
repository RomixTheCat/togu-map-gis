# TOGU floor plans

Run the commands below from the GIS repository root, the directory containing
`togu.qgz`.

## Select a floor

Open `togu.qgz` in QGIS.

Each floor from 1 through 6 has a raster at `raster/floor<N>.tif` and filtered
views of five layers in `togu.gpkg` — `building`, `corridors`, `doors`, `rooms`,
and `stairs`. Before comparing a layer with a raster, check its subset filter.
For example, `"floor" = 1` selects the first floor.

## Edit the data

- Edit geometry in QGIS. Select the layer for the target floor and verify that
  new features receive the matching integer `floor` value.
- Keep the plans aligned near the origin in EPSG:3857. If the task requires
  geographic placement, use control points with known coordinates.
- Before replacing a GeoTIFF, record its CRS, extent, and pixel size. Preserve
  its filename, project-relative path, and alignment with the floor's vectors.

Use GDAL to inspect the relevant raster and vector layer.
Adjust the floor number and layer name as needed.

```sh
gdalinfo raster/floor1.tif
ogrinfo -ro -so togu.gpkg building
```

## Build GeoJSON

Run `just build` from the GIS repository root.
Verify that `build/` contains one GeoJSON file per layer with matching
feature counts, IDs, attributes, and EPSG:3857 coordinates.

## Maintain GeoPackage columns

See [README.md](README.md) for the schema. Update its Russian documentation
when columns, geometry types, defaults, or allowed values change.

All five tables share these columns. Only `fid` is required by the database.

- `fid` (`INTEGER`) is the primary key within each table. Let GeoPackage assign
  it and preserve existing IDs.
- `geom` stores a `MULTIPOLYGON` for `building`, a `LINESTRING` for `doors`,
  and a `POLYGON` for `corridors`, `rooms`, and `stairs`.
- `floor` (`MEDIUMINT`) must match the floor group (1–6). Keep the QGIS
  default consistent with the subset filter. A null value hides the feature
  from all six groups.

Three tables have additional columns.

- `rooms.number` (`TEXT`) stores the full room label. Preserve Cyrillic
  suffixes such as the one in `635ца`. Use `NULL` for an unknown number.
- `rooms.special` (`TEXT`) stores `wc_male` or `wc_female` for male or female
  restrooms. Use `NULL` for other rooms.
- `stairs.stair_id` (`MEDIUMINT`) links polygons for the same staircase
  across floors. Check adjacent floors before assigning an ID.
- `doors.type` (`TEXT`) uses the QGIS value map. Choose `internal` for an
  interior door, `open` for a passage without a door, or `entrance` for a
  building entrance.

## Verify and submit changes

1. Save layer edits and the project. Reopen the project and check that all
   layers load from relative paths.
2. Review each changed floor at full extent. Zoom in on edited wall junctions
   and check raster alignment. Compare any replacement raster with the
   original measurements.
3. After vector edits, check geometry validity in QGIS, verify `floor` values,
   and confirm that the saved filters select the intended floors.
4. Close QGIS before packaging. Exclude SQLite files ending in `-wal` or `-shm`.
5. Use an imperative change title. List affected floors, files, and checks
   performed. For visible changes, include before and after screenshots
   showing the same area at the same scale.
