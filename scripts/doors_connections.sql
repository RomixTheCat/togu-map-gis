WITH polygons AS (
    SELECT 'rooms' AS object_type, fid AS object_id, floor, geom FROM rooms
    UNION ALL
    SELECT 'corridors', fid, floor, geom FROM corridors
    UNION ALL
    SELECT 'stairs', fid, floor, geom FROM stairs
)
SELECT d.fid AS door_id, p.object_type, p.object_id
FROM doors AS d
JOIN polygons AS p ON d.floor = p.floor
-- Ignore corner contacts and allow 1 mm of rounding error.
WHERE ST_Distance(ST_Line_Interpolate_Point(d.geom, 0.5), ST_Boundary(p.geom)) <= 0.001
ORDER BY door_id, object_type, object_id
