// Product families with the estimated price elasticity: the change in volume, in percent, when the price rises 1%.
let
    Source = ReadCsv("families.csv", {{"family_id", Int64.Type}, {"family", type text}, {"price_elasticity", type number}}),
    Renamed = Table.RenameColumns(Source, {{"family", "Family"}, {"price_elasticity", "Price Elasticity"}})
in
    Renamed
