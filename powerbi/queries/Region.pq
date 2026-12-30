// US Census regions.
let
    Source = ReadCsv("regions.csv", {{"region_id", Int64.Type}, {"region", type text}}),
    Renamed = Table.RenameColumns(Source, {{"region", "Region"}})
in
    Renamed
