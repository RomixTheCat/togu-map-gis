# Поэтажные планы ТОГУ

Проект QGIS содержит планы шести этажей Тихоокеанского государственного университета. На каждом этаже можно посмотреть исходный план и наложить на него векторные контуры здания, помещений, коридоров, лестниц и дверей.

## Как посмотреть этаж

1. Скачай репозиторий целиком и открой [togu.qgz](togu.qgz) в QGIS. Сохрани структуру каталогов, чтобы QGIS нашла данные по относительным путям.
2. На панели «Слои» включи группу нужного этажа и отключи остальные. Например, для третьего этажа оставь включённой только группу `floor3`.
3. Раскрой группу и включи слой `raster`, чтобы сравнить векторные объекты с исходным планом. Для просмотра одних векторов отключи `raster`.

## Где хранятся данные

В каталоге [raster/](raster/) лежат исходные планы в формате GeoTIFF. Номер в имени файла соответствует этажу, от `floor1.tif` до `floor6.tif`.

Файл [togu.gpkg](togu.gpkg) содержит пять векторных слоёв, общих для всех этажей.

## Столбцы таблиц GeoPackage

Во всех пяти таблицах есть три общих столбца. В таблицах `building` и `corridors` других столбцов нет.

| Столбец | Тип | Назначение |
| --- | --- | --- |
| `fid` | `INTEGER` | Первичный ключ. Уникален в пределах таблицы. GeoPackage присваивает его автоматически при создании объекта. |
| `geom` | Зависит от слоя | Геометрия объекта в системе координат EPSG:3857. Типы геометрии указаны ниже. |
| `floor` | `MEDIUMINT` | Номер этажа от 1 до 6. При создании объекта в проекте QGIS подставляет номер этажа выбранной группы. |

На уровне базы данных только `fid` обязателен. Остальные столбцы допускают `NULL`. Объекты без значения `floor` не попадут ни в одну поэтажную группу проекта.

### Геометрия по слоям

| Таблица | Тип `geom` | Что представляет один объект |
| --- | --- | --- |
| `building` | `MULTIPOLYGON` | Контур этажа здания, который может состоять из нескольких частей |
| `corridors` | `POLYGON` | Участок коридора |
| `rooms` | `POLYGON` | Помещение |
| `stairs` | `POLYGON` | Часть лестницы на одном этаже |
| `doors` | `LINESTRING` | Линия дверного или открытого проёма |

### Дополнительные столбцы

| Таблица | Столбец | Тип | Назначение |
| --- | --- | --- | --- |
| `rooms` | `number` | `TEXT` | Номер помещения вместе с буквенными обозначениями, например `635ца`. Если номер не указан, поле содержит `NULL`. |
| `rooms` | `name` | `TEXT` | Название помещения из листа «Кабинеты ТОГУ» файла `rooms.xlsx`. Несколько названий разделены знаком « / ». Если название неизвестно, поле содержит `NULL`. |
| `rooms` | `special` | `TEXT` | Специальное назначение помещения. `wc_male` — мужской туалет, `wc_female` — женский туалет. Для остальных помещений — `NULL`. |
| `stairs` | `stair_id` | `MEDIUMINT` | Общий идентификатор одной лестницы на разных этажах. Например, у лестницы с `stair_id = 1` на каждом из шести этажей свой полигон и свой `fid`. |
| `doors` | `type` | `TEXT` | Тип проёма. В форме QGIS его выбирают из списка ниже. |

| Значение `doors.type` | Значение на плане |
| --- | --- |
| `internal` | Внутренняя дверь |
| `open` | Открытый проход без двери |
| `entrance` | Вход в здание |

### Фильтрация по этажу

В проекте для каждой группы уже настроены фильтры. Если открыть GeoPackage отдельно, для выбора третьего этажа задай фильтр `"floor" = 3` на нужном слое.

## Координаты

Планы совмещены в системе координат EPSG:3857 вблизи начала координат. Их положение условное и не соответствует расположению здания на местности. Для совмещения с картой города потребуется привязка по контрольным точкам с известными координатами.

## Сборка GeoJSON

В каталоге с `togu.gpkg` выполни `just build` или запусти `./scripts/build.sh` напрямую.
Для сборки нужны Bash, Python 3 и `ogr2ogr` из GDAL с поддержкой SpatiaLite.

GitHub Actions сохраняет каждый файл отдельно без ZIP при сборке веток,
пул-реквестов и ручных запусков. После успешной сборки текущей версии
`main` файлы публикуются в корне ветки `geojson`. Для этого GitHub Actions
нужно право записи в эту ветку. Сборки пул-реквестов данные сайта не меняют.

В публичном репозитории сайт может загрузить любой файл по имени без токена.
Например, так можно получить помещения из последней публикации:

```js
const base = "https://raw.githubusercontent.com/RomixTheCat/togu-map-gis/geojson/";
const response = await fetch(base + "rooms.geojson");
if (!response.ok) throw new Error(`HTTP ${response.status}`);
const rooms = await response.json();
```

В каталоге `build/` появится по файлу на слой — `building.geojson`,
`corridors.geojson`, `doors.geojson`, `rooms.geojson` и `stairs.geojson`.
Каждый файл содержит все этажи слоя. Поле `properties.floor` задаёт этаж,
а `id` объекта соответствует `fid` внутри слоя. Координаты остаются
в EPSG:3857. При чтении укажи эту проекцию, если библиотека ожидает WGS 84.

### Связи дверей

`build/doors_connections.json` содержит массив записей, по одной на каждую
связь двери с полигоном того же этажа.

| Поле | Значение |
| --- | --- |
| `door_id` | ID двери в `doors.geojson` |
| `object_type` | Имя слоя — `rooms`, `corridors` или `stairs` |
| `object_id` | ID полигона в указанном слое |

Связь создаётся, если середина линии двери находится в пределах 1 мм
от границы полигона. Касания только концом линии не учитываются.
Контур здания (`building`) исключён. Если у двери нет смежных полигонов,
записей для неё не будет.

### Navigation graph

Use Python 3.10+ with GDAL Python bindings (`python3-gdal` on Ubuntu).
Run `just build` to generate the graph or `just check` to rebuild and validate it.

- `waypoints.geojson` contains points in EPSG:3857. For a room, route to
  a door whose `room_ids` contains the room feature ID. Prefer reachable
  doors with `corridor: true`, then minimise route cost. Shared doors list
  both rooms. Rooms without doors have no destination. Each door retains
  its `door_id`. Stairs and corridors have reference points identified by
  `object_type` and `object_id`. Every point has a `floor`.
- Room paths only connect doors that would otherwise be disconnected on
  that floor. A room with one door has no interior path. Multiple doors
  onto the same corridor remain separate destinations without a shortcut
  through the room.
- `paths.geojson` contains undirected LineStrings. Connect the waypoint
  feature IDs in `from` and `to` in both directions. IDs are local to a build.
  On each floor, straight runs follow the map axes. A 45-degree diagonal
  replaces each right-angle bend, with up to 1.25 m trimmed from each arm.
  Corridor junctions retain straight routes and offer diagonal turns in
  both directions. Door approaches stay perpendicular to axis-aligned walls.
  Segments stay inside the polygon with a 1 mm boundary tolerance. A polygon without doors has no door links.
- On a landing, follow the branch to a corridor exit. A room with its own
  door on that landing can be reached directly. Each door ends its branch,
  so reaching a corridor never requires passing through a room door.
- Stair links join matching non-null `stair_id` values on consecutive floors.
  Use `floor` and `to_floor` to switch floors instead of drawing these links
  as horizontal walking segments.

Run Dijkstra's algorithm with the edge property `cost`. Horizontal travel
costs one unit per metre. Each endpoint at a door without a corridor adds
10 units, so crossing that door adds 20 units. This favours corridor access
while retaining routes through adjoining rooms. Each floor change costs
10 units. These weights are routing preferences, not measured travel times.

Corridor paths share longitudinal centre lines inferred from long parallel
wall sections. Short branches connect doors to these lines. The preference
for straight runs only affects geometry generation, leaving published edge
costs based on actual segment lengths and the penalties above.
