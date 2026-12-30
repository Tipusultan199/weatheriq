// Recommended list price changes. The effects are estimates for one year.
let
    Source = ReadCsv("price_actions.csv", {
        {"sku_id", Int64.Type}, {"decision", type text}, {"reason", type text}, {"list_price", type number}, {"price_change", Percentage.Type},
        {"new_price", type number}, {"sales_effect", type number}, {"contribution_effect", type number},
        {"effect_low", type number}, {"effect_high", type number}
    }),
    Renamed = Table.RenameColumns(Source, {{"decision", "Decision"}, {"reason", "Reason"}})
in
    Renamed
