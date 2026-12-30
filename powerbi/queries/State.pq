// States: building permits are real Census Bureau data, sales are synthetic. Both cover the last 12 months.
let
    Source = ReadCsv("states.csv", {
        {"state", type text}, {"state_name", type text}, {"region_id", Int64.Type}, {"division", type text}, {"permits_12m", Int64.Type},
        {"permits_prior_12m", Int64.Type}, {"distributors", Int64.Type}, {"net_sales_12m", type number}, {"average_sales_12m", type number},
        {"headroom", type number}, {"rank", Int64.Type}, {"position", type text}
    }),
    Renamed = Table.RenameColumns(Source, {
        {"state", "State Code"}, {"state_name", "State"}, {"division", "Division"}, {"rank", "Market Rank"}, {"position", "Market Position"}
    })
in
    Renamed
